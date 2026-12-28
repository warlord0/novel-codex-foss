import re
import unicodedata
from typing import Annotated

import schemas  # pyright: ignore[reportImplicitRelativeImport]
from database import get_db  # pyright: ignore[reportImplicitRelativeImport]
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from models import Book, Chapter  # pyright: ignore[reportImplicitRelativeImport]
from services.embeddings import (  # pyright: ignore[reportImplicitRelativeImport]
    embed_chapter,
)
from services.fts_search import (  # pyright: ignore[reportImplicitRelativeImport]
    index_chapter_fts,
)
from services.spelling import (  # pyright: ignore[reportImplicitRelativeImport]
    convert_to_british,
    count_american_spellings,
)
from sqlalchemy import func
from sqlalchemy.orm import Session

CHAPTER_NOT_FOUND_MESSAGE = "Chapter not found"


def update_book_word_count(db: Session, book_id: int):
    """Update the total word count for a book by summing all its chapters"""
    total_words = (
        db.query(func.sum(Chapter.word_count)).filter(Chapter.book_id == book_id).scalar()
    ) or 0

    book = db.query(Book).filter(Book.id == book_id).first()
    if book:
        book.word_count = total_words
        db.commit()


def reorder_chapter_sequence(
    db: Session, chapter_id: int, book_id: int, old_sequence: int, new_sequence: int
):
    """Reorder chapters when a chapter's sequence number changes."""
    if new_sequence < old_sequence:
        # Moved up, shift chapters between new_sequence and old_sequence down
        chapters_to_update = (
            db.query(Chapter)
            .filter(
                Chapter.book_id == book_id,
                Chapter.id != chapter_id,
                Chapter.sequence >= new_sequence,
                Chapter.sequence < old_sequence,
            )
            .all()
        )
        for ch in chapters_to_update:
            ch.sequence += 1
    else:
        # Moved down, shift chapters between old_sequence and new_sequence up
        chapters_to_update = (
            db.query(Chapter)
            .filter(
                Chapter.book_id == book_id,
                Chapter.id != chapter_id,
                Chapter.sequence > old_sequence,
                Chapter.sequence <= new_sequence,
            )
            .all()
        )
        for ch in chapters_to_update:
            ch.sequence -= 1


router = APIRouter(
    prefix="/chapters",
    tags=["Chapters"],
    responses={404: {"description": "Not found"}},
)


# Create/read-all/search/update/update-content/delete/legacy-search moved
# to GraphQL (see archive/graphql-poc-proposal.md, REST
# retirement phase). search-content, pronoun-check, batch,
# spelling-check, and convert-spelling below stay REST -- see each
# endpoint's own docstring / MCP callers.


def _build_line_result(
    chapter: Chapter, content: str, start_pos: int, match_text: str
) -> dict[str, str | int]:
    """Build a line-based search result."""
    lines = content[:start_pos].split("\n")
    line_num = len(lines)
    line_text = content.split("\n")[line_num - 1] if line_num > 0 else ""

    return {
        "chapter_id": chapter.id,
        "chapter_title": chapter.title,
        "chapter_sequence": chapter.sequence,
        "book_id": chapter.book_id,
        "line_number": line_num,
        "line_text": line_text,
        "match_text": match_text,
        "position": start_pos,
    }


def _build_snippet_result(
    chapter: Chapter,
    content: str,
    start_pos: int,
    end_pos: int,
    match_text: str,
    context_chars: int,
) -> dict[str, str | int | bool]:
    """Build a snippet-based search result."""
    start = max(0, start_pos - context_chars)
    end = min(len(content), end_pos + context_chars)
    snippet = content[start:end]

    preceding_text = content[:start_pos]
    paragraph_num = preceding_text.count("\n\n") + 1

    return {
        "chapter_id": chapter.id,
        "chapter_title": chapter.title,
        "chapter_sequence": chapter.sequence,
        "book_id": chapter.book_id,
        "snippet": snippet,
        "match_text": match_text,
        "position": start_pos,
        "paragraph_estimate": paragraph_num,
        "is_truncated_start": start > 0,
        "is_truncated_end": end < len(content),
    }


def _process_regex_matches(
    chapter: Chapter,
    pattern: re.Pattern[str],
    return_lines: bool,
    context_chars: int,
    results: list[dict[str, str | int | bool]],
    limit: int,
) -> bool:
    """Process regex matches for a chapter. Returns True if limit reached."""
    if not chapter.content:
        return False

    content = chapter.content
    for match in pattern.finditer(content):
        start_pos = match.start()
        end_pos = match.end()
        match_text = match.group()

        if return_lines:
            results.append(_build_line_result(chapter, content, start_pos, match_text))
        else:
            results.append(
                _build_snippet_result(
                    chapter, content, start_pos, end_pos, match_text, context_chars
                )
            )

        if len(results) >= limit:
            return True

    return False


def _normalize_for_search(s: str) -> str:
    """Lowercase and strip diacritics for accent-insensitive search.

    Decompose to NFD so that each precomposed character becomes a base
    letter + combining mark(s), then discard every combining mark (Unicode
    category 'Mn').  Because NFC-encoded text maps one code-point → one
    code-point after this transform, the resulting string has the same
    length as the input, so byte/char offsets are preserved.
    """
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def _process_literal_matches(
    chapter: Chapter,
    query: str,
    return_lines: bool,
    context_chars: int,
    results: list[dict[str, str | int | bool]],
    limit: int,
) -> bool:
    """Process literal string matches for a chapter. Returns True if limit reached."""
    if not chapter.content:
        return False

    content = chapter.content
    content_norm = _normalize_for_search(content)
    query_norm = _normalize_for_search(query)
    match_len = len(query_norm)
    pos = 0

    while pos < len(content_norm):
        found_pos = content_norm.find(query_norm, pos)
        if found_pos == -1:
            break

        start_pos = found_pos
        end_pos = found_pos + match_len
        match_text = content[start_pos:end_pos]

        if return_lines:
            results.append(_build_line_result(chapter, content, start_pos, match_text))
        else:
            results.append(
                _build_snippet_result(
                    chapter, content, start_pos, end_pos, match_text, context_chars
                )
            )

        pos = found_pos + 1

        if len(results) >= limit:
            return True

    return False


@router.get("/search-content")
def search_content_across_chapters(
    db: Annotated[Session, Depends(get_db)],
    query: Annotated[str, Query(description="Text or regex pattern to search for")],
    project_id: Annotated[int | None, Query(description="Filter by project ID")] = None,
    book_id: Annotated[int | None, Query(description="Filter by book ID")] = None,
    use_regex: Annotated[bool, Query(description="Treat query as regex pattern")] = False,
    context_chars: Annotated[int, Query(description="Characters of context around match")] = 200,
    return_lines: Annotated[
        bool, Query(description="Return line numbers instead of snippets")
    ] = False,
    limit: int = 50,
):
    """
    Search for text/regex across chapters and return matches with context or line numbers.
    Much more efficient than loading full chapters for AI analysis.

    Returns either:
    - Snippets with surrounding context (default)
    - Line numbers with matching text (if return_lines=true)
    """
    # Build query
    db_query = db.query(Chapter).filter(Chapter.content.isnot(None))

    if book_id:
        db_query = db_query.filter(Chapter.book_id == book_id)
    elif project_id:
        db_query = db_query.join(Book).filter(Book.project_id == project_id)

    chapters = db_query.all()
    results: list[dict[str, str | int | bool]] = []

    # Compile regex pattern if needed
    pattern = None
    if use_regex:
        try:
            pattern = re.compile(query, re.IGNORECASE)
        except re.error as e:
            raise HTTPException(status_code=400, detail=f"Invalid regex pattern: {str(e)}") from e

    # Process each chapter
    for chapter in chapters:
        if use_regex and pattern:
            limit_reached = _process_regex_matches(
                chapter, pattern, return_lines, context_chars, results, limit
            )
        else:
            limit_reached = _process_literal_matches(
                chapter, query, return_lines, context_chars, results, limit
            )

        if limit_reached:
            break

    return {
        "query": query,
        "use_regex": use_regex,
        "return_lines": return_lines,
        "total_matches": len(results),
        "matches": results,
    }


def _get_pronoun_sets() -> dict[str, set[str]]:
    """Get the pronoun sets for validation."""
    return {
        "he/him": {"he", "him", "his", "himself"},
        "she/her": {"she", "her", "hers", "herself"},
        "they/them": {"they", "them", "their", "theirs", "themselves"},
    }


def _validate_and_get_incorrect_pronouns(expected_pronouns: str) -> set[str]:
    """Validate expected pronouns and return the set of incorrect pronouns."""
    pronoun_sets = _get_pronoun_sets()
    expected = pronoun_sets.get(expected_pronouns.lower())

    if not expected:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid pronoun set. Use: {', '.join(pronoun_sets.keys())}",
        )

    all_pronouns: set[str] = set()
    for pronouns in pronoun_sets.values():
        all_pronouns.update(pronouns)

    return all_pronouns - expected


def _build_pronoun_mismatch_result(
    chapter: Chapter, content: str, pos: int, context_text: str, pronoun: str
) -> dict[str, str | int]:
    """Build a pronoun mismatch result dictionary."""
    lines = content[:pos].split("\n")
    line_num = len(lines)
    line_text = content.split("\n")[line_num - 1] if line_num > 0 else ""

    return {
        "chapter_id": chapter.id,
        "chapter_title": chapter.title,
        "chapter_sequence": chapter.sequence,
        "book_id": chapter.book_id,
        "line_number": line_num,
        "line_text": line_text,
        "context": context_text,
        "incorrect_pronoun": pronoun,
        "position": pos,
    }


def _check_chapter_for_pronoun_mismatches(
    chapter: Chapter,
    character_name: str,
    incorrect_pronouns: set[str],
    mismatches: list[dict[str, str | int]],
    limit: int,
) -> bool:
    """Check a chapter for pronoun mismatches. Returns True if limit reached."""
    if not chapter.content:
        return False

    content = chapter.content
    char_pattern = re.compile(rf"\b{re.escape(character_name)}\b.{{0,150}}", re.IGNORECASE)

    for match in char_pattern.finditer(content):
        context = match.group().lower()

        for pronoun in incorrect_pronouns:
            if re.search(rf"\b{pronoun}\b", context):
                mismatch = _build_pronoun_mismatch_result(
                    chapter, content, match.start(), match.group(), pronoun
                )
                mismatches.append(mismatch)

                if len(mismatches) >= limit:
                    return True

    return False


@router.get("/pronoun-check")
def find_pronoun_mismatches(
    db: Annotated[Session, Depends(get_db)],
    character_name: Annotated[str, Query(description="Character name to search for")],
    expected_pronouns: Annotated[
        str, Query(description="Expected pronouns (he/him, she/her, they/them)")
    ],
    project_id: Annotated[int | None, Query(description="Filter by project ID")] = None,
    book_id: Annotated[int | None, Query(description="Filter by book ID")] = None,
    limit: int = 100,
):
    """
    Find potential pronoun mismatches for a character.
    Searches for character mentions and checks nearby pronouns.
    """
    incorrect_pronouns = _validate_and_get_incorrect_pronouns(expected_pronouns)

    # Build query
    db_query = db.query(Chapter).filter(Chapter.content.isnot(None))

    if book_id:
        db_query = db_query.filter(Chapter.book_id == book_id)
    elif project_id:
        db_query = db_query.join(Book).filter(Book.project_id == project_id)

    chapters = db_query.all()
    mismatches: list[dict[str, str | int]] = []

    # Check each chapter for mismatches
    for chapter in chapters:
        limit_reached = _check_chapter_for_pronoun_mismatches(
            chapter, character_name, incorrect_pronouns, mismatches, limit
        )
        if limit_reached:
            break

    return {
        "character_name": character_name,
        "expected_pronouns": expected_pronouns,
        "total_mismatches": len(mismatches),
        "mismatches": mismatches,
    }


@router.get("/batch")
def get_chapters_batch(
    db: Annotated[Session, Depends(get_db)],
    chapter_ids: Annotated[str, Query(description="Comma-separated chapter IDs")],
    include_content: bool = True,
):
    """
    Retrieve multiple chapters in one call.
    More efficient than multiple individual requests.
    """
    # Parse chapter IDs
    try:
        ids = [int(id_str.strip()) for id_str in chapter_ids.split(",")]
    except ValueError as e:
        raise HTTPException(status_code=400, detail="Invalid chapter IDs") from e

    chapters = db.query(Chapter).filter(Chapter.id.in_(ids)).all()

    results: list[dict[str, int | str | None]] = []
    for chapter in chapters:
        chapter_data: dict[str, int | str | None] = {
            "id": chapter.id,
            "book_id": chapter.book_id,
            "sequence": chapter.sequence,
            "title": chapter.title,
            "word_count": chapter.word_count,
            "created_at": str(chapter.created_at),
            "updated_at": str(chapter.updated_at),
        }

        if include_content:
            chapter_data["content"] = chapter.content or ""

        results.append(chapter_data)

    return {
        "requested_ids": ids,
        "found_count": len(results),
        "chapters": results,
    }


@router.get("/{chapter_id}/spelling-check")
def check_chapter_spelling(chapter_id: int, db: Annotated[Session, Depends(get_db)]):
    """Count American spellings in a chapter's content without transferring the content itself.
    For a retrospective check on a chapter written before this feature existed.
    """
    db_chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if db_chapter is None:
        raise HTTPException(status_code=404, detail=CHAPTER_NOT_FOUND_MESSAGE)

    return {
        "chapter_id": chapter_id,
        "american_spellings_count": count_american_spellings(db_chapter.content),
    }


@router.post("/{chapter_id}/convert-spelling", response_model=schemas.ChapterResponse)
def convert_chapter_spelling(
    chapter_id: int,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
):
    """Replace American spellings in a chapter's content with British equivalents.
    The previous version is snapshotted to chapter history automatically.
    """
    db_chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if db_chapter is None:
        raise HTTPException(status_code=404, detail=CHAPTER_NOT_FOUND_MESSAGE)

    if db_chapter.content:
        db_chapter.content = convert_to_british(db_chapter.content)
        db.commit()
        db.refresh(db_chapter)
        background_tasks.add_task(embed_chapter, db_chapter.id, db_chapter.content)
        background_tasks.add_task(
            index_chapter_fts,
            db_chapter.id,
            db_chapter.title,
            db_chapter.content,
            db_chapter.book_id,
        )

    db_chapter.american_spellings_count = count_american_spellings(db_chapter.content)  # type: ignore[attr-defined]
    return db_chapter
