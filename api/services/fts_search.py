"""FTS5 full-text search service using SQLite's built-in BM25 ranking.

FTS5 virtual tables
───────────────────
fts_chapters       title, content, chapter_id UNINDEXED, book_id UNINDEXED, project_id UNINDEXED
fts_lore_documents title, content, document_id UNINDEXED, project_id UNINDEXED, folder_id UNINDEXED
fts_characters     name, aliases, description, character_id UNINDEXED, project_id UNINDEXED

All tables use the ``porter unicode61`` tokenizer for stemming and Unicode support.
BM25 scores are negative floats — more negative = more relevant.

Background task functions create their own sessions (same pattern as embeddings.py).
Search functions accept a live session from the request cycle.

Unlike semantic search, FTS is purely synchronous (no Ollama calls needed).
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Strip FTS5 special characters that cause parse errors in MATCH expressions
_FTS5_SPECIAL = re.compile(r'["\'^*()\[\]]')


def _to_fts5_query(query: str) -> str:
    """Sanitize a natural-language query string for FTS5 MATCH.

    Removes FTS5 syntax characters that could cause parse errors.
    Words are space-separated, giving implicit AND semantics.
    Porter stemming still applies via the tokenizer — 'practitioner'
    matches 'practice', 'practicing', etc.
    """
    safe = _FTS5_SPECIAL.sub(" ", query).strip()
    if not safe:
        return '""'
    return safe


# ── Background index tasks (each owns its session) ────────────────────────────


def index_chapter_fts(chapter_id: int, title: str, content: str, book_id: int) -> None:
    """Upsert a chapter into the FTS index. Designed for use as a background task."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        row = db.execute(
            text("SELECT project_id FROM books WHERE id = :bid"), {"bid": book_id}
        ).fetchone()
        project_id = row[0] if row else None

        db.execute(text("DELETE FROM fts_chapters WHERE chapter_id = :cid"), {"cid": chapter_id})
        db.execute(
            text(
                "INSERT INTO fts_chapters(title, content, chapter_id, book_id, project_id) "
                "VALUES (:title, :content, :cid, :bid, :pid)"
            ),
            {
                "title": title or "",
                "content": content or "",
                "cid": chapter_id,
                "bid": book_id,
                "pid": project_id,
            },
        )
        db.commit()
        logger.info("FTS indexed chapter %d", chapter_id)
    except Exception:
        logger.exception("FTS index failed for chapter %d", chapter_id)
    finally:
        db.close()


def delete_chapter_fts(chapter_id: int) -> None:
    """Remove a chapter from the FTS index."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM fts_chapters WHERE chapter_id = :cid"), {"cid": chapter_id})
        db.commit()
    except Exception:
        logger.exception("FTS delete failed for chapter %d", chapter_id)
    finally:
        db.close()


def index_lore_document_fts(
    document_id: int,
    title: str,
    content: str,
    project_id: int,
    folder_id: int | None,
) -> None:
    """Upsert a lore document into the FTS index. Designed for use as a background task."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(
            text("DELETE FROM fts_lore_documents WHERE document_id = :did"), {"did": document_id}
        )
        db.execute(
            text(
                "INSERT INTO fts_lore_documents"
                "(title, content, document_id, project_id, folder_id) "
                "VALUES (:title, :content, :did, :pid, :fid)"
            ),
            {
                "title": title or "",
                "content": content or "",
                "did": document_id,
                "pid": project_id,
                "fid": folder_id,
            },
        )
        db.commit()
        logger.info("FTS indexed lore document %d", document_id)
    except Exception:
        logger.exception("FTS index failed for lore document %d", document_id)
    finally:
        db.close()


def delete_lore_document_fts(document_id: int) -> None:
    """Remove a lore document from the FTS index."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(
            text("DELETE FROM fts_lore_documents WHERE document_id = :did"), {"did": document_id}
        )
        db.commit()
    except Exception:
        logger.exception("FTS delete failed for lore document %d", document_id)
    finally:
        db.close()


def index_character_fts(
    character_id: int,
    name: str,
    aliases: str | None,
    description: str | None,
    project_id: int,
) -> None:
    """Upsert a character into the FTS index. Designed for use as a background task."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(
            text("DELETE FROM fts_characters WHERE character_id = :cid"), {"cid": character_id}
        )
        db.execute(
            text(
                "INSERT INTO fts_characters(name, aliases, description, character_id, project_id) "
                "VALUES (:name, :aliases, :description, :cid, :pid)"
            ),
            {
                "name": name or "",
                "aliases": aliases or "",
                "description": description or "",
                "cid": character_id,
                "pid": project_id,
            },
        )
        db.commit()
        logger.info("FTS indexed character %d", character_id)
    except Exception:
        logger.exception("FTS index failed for character %d", character_id)
    finally:
        db.close()


def delete_character_fts(character_id: int) -> None:
    """Remove a character from the FTS index."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(
            text("DELETE FROM fts_characters WHERE character_id = :cid"), {"cid": character_id}
        )
        db.commit()
    except Exception:
        logger.exception("FTS delete failed for character %d", character_id)
    finally:
        db.close()


# ── Search functions (called within a request) ────────────────────────────────


def _apply_chapter_filter(
    row: tuple[object, ...],
    book_id: int | None,
    project_id: int | None,
) -> bool:
    """Return True if the chapter row passes the book/project filter."""
    _, book_id_, project_id_, *_ = row
    if book_id is not None and book_id_ != book_id:
        return False
    if project_id is not None and project_id_ != project_id:
        return False
    return True


def search_chapters_fts(
    query: str,
    db: "Session",
    k: int = 10,
    book_id: int | None = None,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    """Search chapters using FTS5 BM25 ranking.

    Returns up to *k* results ordered by relevance.  Each result includes a
    ``rank`` field (negative float; more negative = more relevant) and a
    ``snippet`` with matched terms highlighted by [[ and ]].

    When *book_id* or *project_id* is provided, results are over-fetched from
    FTS and post-filtered so that the best-ranked match in the filtered set is
    not missed.
    """
    from sqlalchemy import text

    fts_q = _to_fts5_query(query)
    filtering = book_id is not None or project_id is not None
    fetch_k = min(k * 10, 500) if filtering else k

    try:
        rows = db.execute(
            text(
                "SELECT chapter_id, book_id, project_id, title, "
                "bm25(fts_chapters) AS rank, "
                "snippet(fts_chapters, 1, '[[', ']]', '...', 32) AS snippet "
                "FROM fts_chapters "
                "WHERE fts_chapters MATCH :q "
                "ORDER BY rank "
                "LIMIT :k"
            ),
            {"q": fts_q, "k": fetch_k},
        ).fetchall()
    except Exception:
        logger.exception("FTS chapter search failed for query %r", query)
        return []

    results: list[dict[str, object]] = []
    for row in rows:
        if not _apply_chapter_filter(row, book_id, project_id):
            continue
        chapter_id_, book_id_, project_id_, title_, rank_, snippet_ = row
        results.append(
            {
                "chapter_id": chapter_id_,
                "book_id": book_id_,
                "project_id": project_id_,
                "title": title_,
                "rank": rank_,
                "snippet": snippet_,
            }
        )
        if len(results) == k:
            break
    return results


def search_lore_fts(
    query: str,
    db: "Session",
    k: int = 10,
    project_id: int | None = None,
    folder_id: int | None = None,
) -> list[dict[str, object]]:
    """Search lore documents using FTS5 BM25 ranking."""
    from sqlalchemy import text

    fts_q = _to_fts5_query(query)
    filtering = project_id is not None or folder_id is not None
    fetch_k = min(k * 10, 500) if filtering else k

    try:
        rows = db.execute(
            text(
                "SELECT document_id, project_id, folder_id, title, "
                "bm25(fts_lore_documents) AS rank, "
                "snippet(fts_lore_documents, 1, '[[', ']]', '...', 32) AS snippet "
                "FROM fts_lore_documents "
                "WHERE fts_lore_documents MATCH :q "
                "ORDER BY rank "
                "LIMIT :k"
            ),
            {"q": fts_q, "k": fetch_k},
        ).fetchall()
    except Exception:
        logger.exception("FTS lore search failed for query %r", query)
        return []

    results: list[dict[str, object]] = []
    for row in rows:
        doc_id_, project_id_, folder_id_, title_, rank_, snippet_ = row
        if project_id is not None and project_id_ != project_id:
            continue
        if folder_id is not None and folder_id_ != folder_id:
            continue
        results.append(
            {
                "document_id": doc_id_,
                "project_id": project_id_,
                "folder_id": folder_id_,
                "title": title_,
                "rank": rank_,
                "snippet": snippet_,
            }
        )
        if len(results) == k:
            break
    return results


def search_characters_fts(
    query: str,
    db: "Session",
    k: int = 10,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    """Search characters using FTS5 BM25 ranking across name, aliases, and description."""
    from sqlalchemy import text

    fts_q = _to_fts5_query(query)
    filtering = project_id is not None
    fetch_k = min(k * 10, 500) if filtering else k

    try:
        rows = db.execute(
            text(
                "SELECT character_id, project_id, name, aliases, "
                "bm25(fts_characters) AS rank, "
                "snippet(fts_characters, 2, '[[', ']]', '...', 32) AS snippet "
                "FROM fts_characters "
                "WHERE fts_characters MATCH :q "
                "ORDER BY rank "
                "LIMIT :k"
            ),
            {"q": fts_q, "k": fetch_k},
        ).fetchall()
    except Exception:
        logger.exception("FTS character search failed for query %r", query)
        return []

    results: list[dict[str, object]] = []
    for row in rows:
        char_id_, project_id_, name_, aliases_, rank_, snippet_ = row
        if project_id is not None and project_id_ != project_id:
            continue
        results.append(
            {
                "character_id": char_id_,
                "project_id": project_id_,
                "name": name_,
                "aliases": aliases_,
                "rank": rank_,
                "snippet": snippet_,
            }
        )
        if len(results) == k:
            break
    return results
