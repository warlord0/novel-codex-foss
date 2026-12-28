"""GraphQL resolvers for the POC scaffold (see archive/graphql-poc-proposal.md).

Sync resolvers only, matching the codebase's fully synchronous SQLAlchemy
session (api/database.py) -- see the proposal doc's "Sync resolvers, not
async" section for why.

`loreFolders` now eager-loads `documents`/`subfolders` via `selectinload`,
but only the shape the query's own selection set actually asks for (see
`_lore_folder_eager_load_options` below) -- the "selectinload experiment"
from the doc's benchmarking follow-up, now measured rather than deferred.
A query that doesn't select `documents`/`subfolders` still costs one
query; a query that does gets a fixed number of batched queries instead
of N+1. `documentCount` is untouched (not part of any benchmarked case).

Every resolver that can produce a `LoreDocument` returns the same thing --
the raw SQLAlchemy model -- rather than mixing in REST's
`LoreDocumentListResponse` (a Pydantic summary with `folder_id` but no
`content`, and no `folder` relationship). A GraphQL type needs one
consistent backing shape across all its producers; REST's summary schema
was built for REST's own response contract, not this one, so it's not
reused here even though it would have saved a few lines on `documents`.
"""

import asyncio
from collections.abc import Coroutine
from datetime import datetime
from pathlib import Path
from typing import TypedDict, cast

from ariadne import EnumType, MutationType, ObjectType, QueryType, ScalarType
from ariadne.types import Extension
from database import SessionLocal
from graphql import GraphQLError, GraphQLResolveInfo
from graphql.language import FieldNode, SelectionSetNode
from models import (
    Act,
    Book,
    BookCharacter,
    Chapter,
    ChapterCharacter,
    ChapterHistory,
    ChapterTemporalMarker,
    Character,
    CharacterNameCandidate,
    ConfidenceLevel,
    DurationUnit,
    Edition,
    EditionAct,
    EditionChapter,
    LoreDocument,
    LoreFolder,
    PrecisionType,
    Project,
    RelationType,
    Series,
    TimelineEvent,
)
from routes.books import delete_old_cover_image
from routes.chapters import reorder_chapter_sequence, update_book_word_count
from services.embeddings import (
    delete_chapter_embedding,
    delete_character_embedding,
    delete_lore_document_embedding,
    embed_chapter,
    embed_character,
    embed_lore_document,
)
from services.fts_search import (
    delete_chapter_fts,
    delete_character_fts,
    delete_lore_document_fts,
    index_chapter_fts,
    index_character_fts,
    index_lore_document_fts,
)
from services.lore_search import build_folder_path, search_lore_content
from services.name_registry import classify_name, find_seen_candidate
from services.spelling import count_american_spellings
from services.temporal_calculator import (
    TemporalCalculationError,
    find_dependent_markers,
    recalculate_chapter,
    recalculate_project_timeline,
    validate_temporal_marker,
)
from sqlalchemy import func
from sqlalchemy.orm import Load, Session, selectinload
from utils.edition_resolver import resolve_chapter_content
from utils.publish_exporter import publish_dir
from utils.smart_quotes import smarten_quotes

query = QueryType()
mutation = MutationType()
lore_folder = ObjectType("LoreFolder")
lore_document = ObjectType("LoreDocument")
project = ObjectType("Project")
series = ObjectType("Series")
book = ObjectType("Book")
character = ObjectType("Character")
chapter = ObjectType("Chapter")
# value_parser handles both variable-passed and inline-literal input
# values (graphql-core's default GraphQLScalarType.parse_literal falls
# back to parse_value when no separate literal_parser is set) -- found
# missing when Phase 6's publishedDate input crashed SQLAlchemy with
# "SQLite DateTime type only accepts Python datetime and date objects"
# (verified live via curl, not assumed): with only a serializer defined,
# an input DateTime value arrived as the raw JSON string, unparsed, and
# got assigned straight to a Mapped[datetime] column. Lore's DateTime
# fields (createdAt/updatedAt) never hit this because Lore has no
# DateTime *input* field anywhere in its schema -- output-only until now.
datetime_scalar = ScalarType(
    "DateTime",
    serializer=lambda value: value.isoformat(),
    value_parser=lambda value: datetime.fromisoformat(value),
)

# Bound directly to the backend's own Python enums (models/__init__.py) --
# Ariadne's EnumType accepts an Enum class as its value map, so a resolver
# can return/receive the actual RelationType/DurationUnit/PrecisionType/
# ConfidenceLevel member (matching what SQLAlchemy's Enum(...) columns
# already give/expect) rather than a plain string needing manual .value/
# EnumClass(...) conversion at every read and write site.
relation_type_enum = EnumType("RelationType", RelationType)
duration_unit_enum = EnumType("DurationUnit", DurationUnit)
precision_type_enum = EnumType("PrecisionType", PrecisionType)
confidence_level_enum = EnumType("ConfidenceLevel", ConfidenceLevel)

_CONTENT_PREVIEW_LENGTH = 400  # matches api/routes/lore_documents.py's REST preview length
_CHAPTER_CONTENT_PREVIEW_LENGTH = 300  # matches api/routes/chapters.py's REST preview length


class GraphQLContext(TypedDict):
    db: Session


def _db(info: GraphQLResolveInfo) -> Session:
    # info.context is Any per graphql-core's own stubs -- cast() at this one
    # library boundary, same pattern this codebase already uses for
    # SQLAlchemy tuple-unpacking (see CLAUDE.md).
    return cast(GraphQLContext, info.context)["db"]


class DBSessionExtension(Extension):
    """Opens one SQLAlchemy session per GraphQL request, matching REST's
    one-session-per-request lifecycle (api/database.py's get_db) -- needed
    so the benchmarking plan's SQL query counts are comparing like with
    like, not GraphQL paying extra session-open overhead REST doesn't."""

    def request_started(self, context: GraphQLContext) -> None:
        context["db"] = SessionLocal()

    def request_finished(self, context: GraphQLContext) -> None:
        context["db"].close()


def get_context_value(_request: object, _data: object) -> GraphQLContext:
    return cast(GraphQLContext, {})


# Fire-and-forget scheduling for embed_lore_document/delete_lore_document_embedding
# (async, calls Ollama) -- see the proposal doc's Phase 2 "why these resolvers
# write ORM code directly" section. REST defers these via FastAPI's
# BackgroundTasks; Ariadne has no equivalent, but sync resolvers execute
# directly on the event-loop thread, so asyncio.create_task() works the same
# way -- verified live before relying on it here. The module-level set plus
# add_done_callback is the standard pattern to stop a fire-and-forget task
# from being garbage-collected mid-flight.
_background_tasks: set[asyncio.Task[None]] = set()


def _fire_and_forget(coro: Coroutine[object, object, None]) -> None:
    task = asyncio.get_running_loop().create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


def _not_found(kind: str, object_id: int) -> GraphQLError:
    # Matches REST's HTTPException(404, ...) semantics as closely as
    # GraphQL allows: an entry in the response's `errors` array, not a
    # silent null that would make "not found" look like an empty success.
    # `kind` carries its own domain prefix (e.g. "Lore folder", "Book")
    # since this helper is shared across domains, not Lore-specific.
    return GraphQLError(f"{kind} {object_id} not found")


@query.field("ping")
def resolve_ping(*_args: object) -> str:
    return "pong"


# ── Project + Book (Phase 6 -- see archive/graphql-poc-proposal.md
# "Phase 6: Project + Book") ─────────────────────────────────────────────────
#
# Flat, one-hop relations (Book -> Project, Book -> Series) rather than
# Lore's self-nesting tree, so the selection-set-aware recursive eager-load
# machinery above isn't needed here -- unconditionally eager-loading both
# relations on every books/book query is simpler and
# cheap (one batched query per relation, same shape `selectinload` already
# uses for Lore) rather than worth the extra code to make conditional.

_BOOK_EAGER_OPTIONS = (selectinload(Book.project), selectinload(Book.series))


@query.field("projects")
def resolve_projects(
    _obj: object, info: GraphQLResolveInfo, skip: int = 0, limit: int = 100
) -> list[Project]:
    return _db(info).query(Project).offset(skip).limit(limit).all()


@query.field("project")
def resolve_project(_obj: object, info: GraphQLResolveInfo, id: int) -> Project | None:
    return _db(info).query(Project).filter(Project.id == id).first()


@query.field("books")
def resolve_books(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Book]:
    book_query = _db(info).query(Book).options(*_BOOK_EAGER_OPTIONS)
    if project_id is not None:
        book_query = book_query.filter(Book.project_id == project_id)
    if search:
        book_query = book_query.filter(Book.title.ilike(f"%{search}%"))
    return book_query.offset(skip).limit(limit).all()


@query.field("book")
def resolve_book(_obj: object, info: GraphQLResolveInfo, id: int) -> Book | None:
    return _db(info).query(Book).options(*_BOOK_EAGER_OPTIONS).filter(Book.id == id).first()


@book.field("seriesTitle")
def resolve_book_series_title(book_obj: Book, _info: GraphQLResolveInfo) -> str | None:
    return book_obj.series.title if book_obj.series else None


@book.field("project")
def resolve_book_project(book_obj: Book, _info: GraphQLResolveInfo) -> Project:
    return book_obj.project


@query.field("seriesList")
def resolve_series_list(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Series]:
    series_query = _db(info).query(Series)
    if project_id is not None:
        series_query = series_query.filter(Series.project_id == project_id)
    if search:
        series_query = series_query.filter(Series.title.ilike(f"%{search}%"))
    return series_query.offset(skip).limit(limit).all()


@query.field("series")
def resolve_series(_obj: object, info: GraphQLResolveInfo, id: int) -> Series | None:
    return _db(info).query(Series).filter(Series.id == id).first()


@query.field("characters")
def resolve_characters(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Character]:
    char_query = _db(info).query(Character)
    if project_id is not None:
        char_query = char_query.filter(Character.project_id == project_id)
    # Matches REST's read_characters ordering exactly: favourites first.
    char_query = char_query.order_by(Character.is_favourite.desc(), Character.name.asc())
    return char_query.offset(skip).limit(limit).all()


@query.field("character")
def resolve_character(_obj: object, info: GraphQLResolveInfo, id: int) -> Character | None:
    return _db(info).query(Character).filter(Character.id == id).first()


@query.field("charactersByIds")
def resolve_characters_by_ids(
    _obj: object, info: GraphQLResolveInfo, ids: list[str]
) -> list[Character]:
    # ids arrives as list[str] -- GraphQL's ID scalar delivers str
    # regardless of type hints (same as loreDocumentsByIds).
    id_ints = [int(char_id) for char_id in ids]
    return _db(info).query(Character).filter(Character.id.in_(id_ints)).all()


@character.field("americanSpellingsCount")
def resolve_character_american_spellings_count(
    character_obj: Character, _info: GraphQLResolveInfo
) -> int | None:
    return count_american_spellings(character_obj.description)


@character.field("bookIds")
def resolve_character_book_ids(character_obj: Character, info: GraphQLResolveInfo) -> list[int]:
    links = (
        _db(info)
        .query(BookCharacter.book_id)
        .filter(BookCharacter.character_id == character_obj.id)
        .all()
    )
    return [book_id for (book_id,) in links]


@character.field("bookAppearances")
def resolve_character_book_appearances(
    character_obj: Character, info: GraphQLResolveInfo
) -> list[dict[str, object]]:
    book_links = (
        _db(info)
        .query(BookCharacter.book_id, Book.title)
        .join(Book, Book.id == BookCharacter.book_id)
        .filter(BookCharacter.character_id == character_obj.id)
        .order_by(Book.series_number, Book.title)
        .all()
    )
    return [{"book_id": book_id, "book_title": book_title} for book_id, book_title in book_links]


@character.field("firstAppearance")
def resolve_character_first_appearance(
    character_obj: Character, info: GraphQLResolveInfo
) -> dict[str, object] | None:
    # COALESCE pushes standalone (non-series) books to the back of "book
    # reading order" rather than sorting them first via SQL's NULLS-first
    # default -- see the schema doc comment on CharacterFirstAppearance.
    earliest = (
        _db(info)
        .query(Chapter, Book)
        .join(Book, Book.id == Chapter.book_id)
        .join(ChapterCharacter, ChapterCharacter.chapter_id == Chapter.id)
        .filter(ChapterCharacter.character_id == character_obj.id)
        .order_by(func.coalesce(Book.series_number, 2**31), Book.id, Chapter.sequence)
        .first()
    )
    if earliest is None:
        return None
    chapter, book = earliest
    return {
        "book_id": book.id,
        "book_title": book.title,
        "chapter_id": chapter.id,
        "chapter_title": chapter.title,
        "chapter_sequence": chapter.sequence,
    }


# ── Act (Phase 8) ─────────────────────────────────────────────────────────
# No ObjectType() binding needed -- Act has no custom field resolvers
# (no relations exposed), so default snake_case-to-camelCase attribute
# resolution (convert_names_case=True in main.py) covers every field.


@query.field("acts")
def resolve_acts(
    _obj: object,
    info: GraphQLResolveInfo,
    book_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Act]:
    act_query = _db(info).query(Act)
    if book_id is not None:
        act_query = act_query.filter(Act.book_id == book_id)
    return act_query.order_by(Act.sequence).offset(skip).limit(limit).all()


@query.field("act")
def resolve_act(_obj: object, info: GraphQLResolveInfo, id: int) -> Act | None:
    return _db(info).query(Act).filter(Act.id == id).first()


def _history_count_requested(selection_set: SelectionSetNode | None) -> bool:
    return "historyCount" in _child_fields(selection_set)


def _attach_history_counts(db: Session, chapters: list[Chapter]) -> None:
    """Batch-compute ChapterHistory counts for a list of chapters in one
    grouped query, replacing REST's POST /chapter-history/batch-counts
    (see archive/graphql-poc-proposal.md's "Query joins"
    follow-up). Only called when the query's selection set actually asks
    for historyCount -- same "only pay for what's selected" discipline as
    Lore's selectinload experiment, not an unconditional eager load."""
    if not chapters:
        return
    chapter_ids = [c.id for c in chapters]
    counts = dict(
        db.query(ChapterHistory.chapter_id, func.count(ChapterHistory.id))
        .filter(ChapterHistory.chapter_id.in_(chapter_ids))
        .group_by(ChapterHistory.chapter_id)
        .all()
    )
    for chapter_obj in chapters:
        chapter_obj._history_count = counts.get(chapter_obj.id, 0)  # type: ignore[attr-defined]


@query.field("chapters")
def resolve_chapters(
    _obj: object,
    info: GraphQLResolveInfo,
    book_id: int | None = None,
    search: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Chapter]:
    chapter_query = _db(info).query(Chapter)
    if book_id is not None:
        chapter_query = chapter_query.filter(Chapter.book_id == book_id)
    if search:
        chapter_query = chapter_query.filter(Chapter.title.ilike(f"%{search}%"))
    chapters = chapter_query.order_by(Chapter.sequence).offset(skip).limit(limit).all()
    if _history_count_requested(info.field_nodes[0].selection_set):
        _attach_history_counts(_db(info), chapters)
    return chapters


@query.field("chapter")
def resolve_chapter(_obj: object, info: GraphQLResolveInfo, id: int) -> Chapter | None:
    chapter_obj = _db(info).query(Chapter).filter(Chapter.id == id).first()
    if chapter_obj is not None and _history_count_requested(info.field_nodes[0].selection_set):
        _attach_history_counts(_db(info), [chapter_obj])
    return chapter_obj


@query.field("searchChaptersByTitle")
def resolve_search_chapters_by_title(
    _obj: object,
    info: GraphQLResolveInfo,
    query: str,
    project_id: int | None = None,
    book_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[Chapter]:
    # Matches REST's search_chapters_by_title exactly: independent `if`s,
    # not if/elif -- both filters can apply together if both args given.
    chapter_query = _db(info).query(Chapter).filter(Chapter.title.ilike(f"%{query}%"))
    if book_id is not None:
        chapter_query = chapter_query.filter(Chapter.book_id == book_id)
    if project_id is not None:
        chapter_query = chapter_query.join(Book).filter(Book.project_id == project_id)
    chapters = chapter_query.order_by(Chapter.sequence).offset(skip).limit(limit).all()
    if _history_count_requested(info.field_nodes[0].selection_set):
        _attach_history_counts(_db(info), chapters)
    return chapters


@chapter.field("contentPreview")
def resolve_chapter_content_preview(chapter_obj: Chapter, _info: GraphQLResolveInfo) -> str | None:
    if not chapter_obj.content:
        return None
    return chapter_obj.content[:_CHAPTER_CONTENT_PREVIEW_LENGTH]


@chapter.field("americanSpellingsCount")
def resolve_chapter_american_spellings_count(
    chapter_obj: Chapter, _info: GraphQLResolveInfo
) -> int | None:
    return count_american_spellings(chapter_obj.content)


@chapter.field("historyCount")
def resolve_chapter_history_count(chapter_obj: Chapter, info: GraphQLResolveInfo) -> int:
    precomputed: int | None = getattr(chapter_obj, "_history_count", None)
    if precomputed is not None:
        return precomputed
    # Fallback for chapters not produced by resolve_chapters/resolve_chapter/
    # resolve_search_chapters_by_title (e.g. one returned directly from a
    # mutation) -- a single-row count, no N+1 risk since it's one object.
    return (
        _db(info)
        .query(func.count(ChapterHistory.id))
        .filter(ChapterHistory.chapter_id == chapter_obj.id)
        .scalar()
        or 0
    )


# ── ChapterHistory (Phase 12) ─────────────────────────────────────────────
# No ObjectType() binding -- flat type, no custom field resolver, same
# reasoning as Act/BookCharacter/ChapterCharacter.


@query.field("chapterHistory")
def resolve_chapter_history(
    _obj: object, info: GraphQLResolveInfo, chapter_id: int
) -> list[ChapterHistory]:
    # id DESC as a tiebreaker: history_created_at is a server_default
    # timestamp (see models.py's ChapterHistory), and two edits landing in
    # the same second -- entirely plausible for rapid consecutive
    # saves/autosave -- would otherwise leave "newest first" undefined.
    # REST's original endpoint had this same gap (single-column ORDER BY),
    # just never had a test that exercised same-timestamp rows.
    return (
        _db(info)
        .query(ChapterHistory)
        .filter(ChapterHistory.chapter_id == chapter_id)
        .order_by(ChapterHistory.history_created_at.desc(), ChapterHistory.id.desc())
        .all()
    )


# ── Editions (published edition/version control) ─────────────────────────────
# See docs/architecture/edition-control-proposal.md. No ObjectType() binding
# for Edition -- flat type, same reasoning as ChapterHistory/Act.


@query.field("editions")
def resolve_editions(_obj: object, info: GraphQLResolveInfo, book_id: int) -> list[Edition]:
    return (
        _db(info)
        .query(Edition)
        .filter(Edition.book_id == book_id)
        .order_by(Edition.edition_number.desc())
        .all()
    )


@mutation.field("createEdition")
def resolve_create_edition(
    _obj: object, info: GraphQLResolveInfo, book_id: int, input: dict[str, object]
) -> Edition:
    db = _db(info)
    book_obj = db.get(Book, book_id)
    if book_obj is None:
        raise _not_found("Book", book_id)

    edition_number = input.get("edition_number")
    if edition_number is not None:
        collision = (
            db.query(Edition)
            .filter(Edition.book_id == book_id, Edition.edition_number == edition_number)
            .first()
        )
        if collision is not None:
            raise GraphQLError(f"Book {book_id} already has an edition numbered {edition_number}")
    else:
        highest = (
            db.query(func.max(Edition.edition_number)).filter(Edition.book_id == book_id).scalar()
        )
        edition_number = (highest or 0) + 1

    new_edition = Edition(
        book_id=book_id,
        edition_number=edition_number,
        label=input.get("label"),
        notes=input.get("notes"),
    )
    db.add(new_edition)
    db.flush()  # assign new_edition.id for the manifest rows below

    live_chapters = (
        db.query(Chapter).filter(Chapter.book_id == book_id).order_by(Chapter.sequence).all()
    )
    for chapter_obj in live_chapters:
        db.add(
            EditionChapter(
                edition_id=new_edition.id,
                chapter_id=chapter_obj.id,
                sequence=chapter_obj.sequence,
                title=chapter_obj.title,
                word_count=chapter_obj.word_count,
            )
        )

    live_acts = db.query(Act).filter(Act.book_id == book_id).order_by(Act.sequence).all()
    for act_obj in live_acts:
        db.add(
            EditionAct(
                edition_id=new_edition.id,
                sequence=act_obj.sequence,
                title=act_obj.title,
                description=act_obj.description,
                starts_at_chapter=act_obj.starts_at_chapter,
            )
        )

    db.commit()
    db.refresh(new_edition)
    return new_edition


def _collect_chapter_diff(
    db: Session, edition: Edition, live_chapters: list[Chapter]
) -> tuple[list[Chapter], list[dict[str, object]], list[dict[str, object]]]:
    """Additions/removals/changes between an edition's manifest and the
    book's current live chapters. "Changed" means either the title differs
    from the manifest (title-only edits don't fire the history trigger, so
    the manifest is the only record of what it was) or the resolved
    historical content differs from live content (reuses Bite 5's
    resolver directly, rather than re-deriving "has this chapter changed"
    from chapter_history existence -- comparing actual content is the
    correct definition of "would a re-export produce different bytes").
    """
    manifest_chapters = {
        ec.chapter_id: ec
        for ec in db.query(EditionChapter).filter(EditionChapter.edition_id == edition.id).all()
    }
    live_by_id = {c.id: c for c in live_chapters}

    added = [c for c in live_chapters if c.id not in manifest_chapters]

    removed: list[dict[str, object]] = [
        {
            "chapter_id": chapter_id,
            "title": ec.title,
            "word_count_delta": -(ec.word_count or 0),
        }
        for chapter_id, ec in manifest_chapters.items()
        if chapter_id not in live_by_id
    ]

    changed: list[dict[str, object]] = []
    for chapter_id, ec in manifest_chapters.items():
        live = live_by_id.get(chapter_id)
        if live is None:
            continue
        resolved_content = resolve_chapter_content(db, chapter_id, edition.created_at)
        if live.title != ec.title or live.content != resolved_content:
            changed.append(
                {
                    "chapter_id": chapter_id,
                    "title": live.title,
                    "word_count_delta": (live.word_count or 0) - (ec.word_count or 0),
                }
            )

    return added, removed, changed


def _acts_changed(db: Session, edition: Edition, live_acts: list[Act]) -> bool:
    manifest_acts = (
        db.query(EditionAct)
        .filter(EditionAct.edition_id == edition.id)
        .order_by(EditionAct.sequence)
        .all()
    )
    if len(manifest_acts) != len(live_acts):
        return True
    return any(
        ea.title != act.title
        or ea.description != act.description
        or ea.starts_at_chapter != act.starts_at_chapter
        for ea, act in zip(manifest_acts, live_acts, strict=True)
    )


@query.field("bookEditionDiff")
def resolve_book_edition_diff(
    _obj: object, info: GraphQLResolveInfo, book_id: int, since_edition_id: int | None = None
) -> dict[str, object]:
    """What's changed in a book's live state since a given edition (or
    since nothing, if none exists yet) -- the decision aid shown before
    publishing a new one. No automatic bump threshold; the author always
    decides what's significant enough."""
    db = _db(info)
    book_obj = db.get(Book, book_id)
    if book_obj is None:
        raise _not_found("Book", book_id)

    if since_edition_id is not None:
        edition = (
            db.query(Edition)
            .filter(Edition.id == since_edition_id, Edition.book_id == book_id)
            .first()
        )
        if edition is None:
            raise _not_found("Edition", since_edition_id)
    else:
        edition = (
            db.query(Edition)
            .filter(Edition.book_id == book_id)
            .order_by(Edition.edition_number.desc())
            .first()
        )

    live_chapters = (
        db.query(Chapter).filter(Chapter.book_id == book_id).order_by(Chapter.sequence).all()
    )

    if edition is None:
        # Nothing to diff against -- every live chapter/act counts as new,
        # matching how "no release yet" is treated as a draft state
        # throughout this feature (see the proposal doc's "Release
        # workflow" section). Front matter (title/synopsis/dedication) is
        # never part of this -- an edition snapshots the manuscript, not
        # marketing copy (see the Edition model's own docstring).
        live_acts = db.query(Act).filter(Act.book_id == book_id).order_by(Act.sequence).all()
        return {
            "chapters_added": live_chapters,
            "chapters_removed": [],
            "chapters_changed": [],
            "acts_changed": len(live_acts) > 0,
            "word_count_delta": sum(c.word_count or 0 for c in live_chapters),
        }

    live_acts = db.query(Act).filter(Act.book_id == book_id).order_by(Act.sequence).all()
    added, removed, changed = _collect_chapter_diff(db, edition, live_chapters)

    manifest_word_count_total = (
        db.query(func.sum(EditionChapter.word_count))
        .filter(EditionChapter.edition_id == edition.id)
        .scalar()
        or 0
    )
    live_word_count_total = sum(c.word_count or 0 for c in live_chapters)

    return {
        "chapters_added": added,
        "chapters_removed": removed,
        "chapters_changed": changed,
        "acts_changed": _acts_changed(db, edition, live_acts),
        "word_count_delta": live_word_count_total - manifest_word_count_total,
    }


def _book_change_summary(db: Session, book_obj: Book) -> tuple[bool, int]:
    """(has_unreleased_changes, chapters_changed_count) since the book's
    latest edition, or (True, live chapter count) if it has none yet.

    Reuses Bite 6's diff collectors directly rather than a separate,
    cheaper-but-less-precise check (e.g. comparing `updated_at` timestamps)
    -- at this app's scale (a personal library, not a high-traffic
    service), a handful of small queries per book costs nothing worth
    optimising away.

    Front matter (title/synopsis/dedication) never contributes here --
    an edition snapshots the manuscript (chapters/acts), not marketing
    copy, so a synopsis fix must never force a new edition, and every
    export always reads Book.title/synopsis/dedication live regardless of
    which edition is being exported (see the Edition model's docstring
    for the incident that prompted this).
    """
    latest_edition = (
        db.query(Edition)
        .filter(Edition.book_id == book_obj.id)
        .order_by(Edition.edition_number.desc())
        .first()
    )
    live_chapters = (
        db.query(Chapter).filter(Chapter.book_id == book_obj.id).order_by(Chapter.sequence).all()
    )

    if latest_edition is None:
        return True, len(live_chapters)

    added, removed, changed = _collect_chapter_diff(db, latest_edition, live_chapters)
    live_acts = db.query(Act).filter(Act.book_id == book_obj.id).order_by(Act.sequence).all()
    acts_changed = _acts_changed(db, latest_edition, live_acts)

    chapters_changed_count = len(added) + len(removed) + len(changed)
    has_changes = chapters_changed_count > 0 or acts_changed
    return has_changes, chapters_changed_count


@book.field("hasUnreleasedChanges")
def resolve_book_has_unreleased_changes(book_obj: Book, info: GraphQLResolveInfo) -> bool:
    has_changes, _chapters_changed_count = _book_change_summary(_db(info), book_obj)
    return has_changes


@query.field("publishExportDir")
def resolve_publish_export_dir(_obj: object, info: GraphQLResolveInfo) -> str:
    return str(publish_dir(info.context["db"]))


@query.field("publishExportStatus")
def resolve_publish_export_status(
    _obj: object, info: GraphQLResolveInfo
) -> list[dict[str, object]]:
    """Batched preflight for PublishExportModal.svelte -- same book selection
    export_for_publishing itself uses (see utils/publish_exporter.py)."""
    db = _db(info)
    books = (
        db.query(Book)
        .filter(Book.publish_to_web == True)  # noqa: E712 - SQLite needs == for boolean
        .filter(Book.series_id.isnot(None))
        .order_by(Book.series_id, Book.series_number)
        .all()
    )

    statuses: list[dict[str, object]] = []
    for book_obj in books:
        latest_edition = (
            db.query(Edition)
            .filter(Edition.book_id == book_obj.id)
            .order_by(Edition.edition_number.desc())
            .first()
        )
        has_changes, chapters_changed_count = _book_change_summary(db, book_obj)
        statuses.append(
            {
                "book_id": book_obj.id,
                "book_title": book_obj.title,
                "series_title": book_obj.series.title if book_obj.series else "",
                "latest_edition_number": (
                    latest_edition.edition_number if latest_edition is not None else None
                ),
                "has_unreleased_changes": has_changes,
                "chapters_changed_count": chapters_changed_count,
            }
        )
    return statuses


# ── Name registry (Phase 12) ──────────────────────────────────────────────
name_registry_entry = ObjectType("NameRegistryEntry")


def _attach_matched_character_names(db: Session, candidates: list[CharacterNameCandidate]) -> None:
    """Batch-resolve matched_character_id -> Character.name in one query,
    stashed as an instance attribute for the field resolver to read back --
    same batching discipline as _attach_history_counts, mirrors REST's
    _names_by_character_id helper (routes/name_registry.py, now retired)."""
    character_ids = {
        c.matched_character_id for c in candidates if c.matched_character_id is not None
    }
    names_by_id: dict[int, str] = {}
    if character_ids:
        names_by_id = dict(
            db.query(Character.id, Character.name).filter(Character.id.in_(character_ids)).all()
        )
    for candidate in candidates:
        candidate._matched_character_name = (  # type: ignore[attr-defined]
            names_by_id.get(candidate.matched_character_id)
            if candidate.matched_character_id is not None
            else None
        )


@name_registry_entry.field("matchedCharacterName")
def resolve_matched_character_name(
    candidate: CharacterNameCandidate, _info: GraphQLResolveInfo
) -> str | None:
    return getattr(candidate, "_matched_character_name", None)


@query.field("nameRegistry")
def resolve_name_registry(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int,
    include_ignored: bool = False,
    skip: int = 0,
    limit: int = 500,
) -> list[CharacterNameCandidate]:
    db = _db(info)
    candidate_query = db.query(CharacterNameCandidate).filter(
        CharacterNameCandidate.project_id == project_id
    )
    if not include_ignored:
        candidate_query = candidate_query.filter(CharacterNameCandidate.ignored.is_(False))
    candidates = (
        candidate_query.order_by(CharacterNameCandidate.occurrences.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    _attach_matched_character_names(db, candidates)
    return candidates


@query.field("checkNameAvailability")
def resolve_check_name_availability(
    _obj: object, info: GraphQLResolveInfo, project_id: int, name: str
) -> dict[str, object]:
    """Check whether a candidate name collides with a registered Character
    or a previously seen (non-ignored) candidate -- for checking a name
    before committing to it, without needing a prior scan of drafted
    prose. Reuses classify_name/find_seen_candidate directly (same
    services.name_registry logic),
    not reimplemented here."""
    db = _db(info)
    known_characters = db.query(Character).filter(Character.project_id == project_id).all()
    result = classify_name(name, known_characters)
    if result.status == "new":
        known_candidates = (
            db.query(CharacterNameCandidate)
            .filter(CharacterNameCandidate.project_id == project_id)
            .all()
        )
        seen = find_seen_candidate(name, known_candidates)
        if seen is not None:
            result = result._replace(
                status="known",
                matched_name=seen.name,
                matched_character_id=seen.matched_character_id,
            )
    return {
        "name": name,
        "status": result.status,
        "matched_to": result.matched_name,
        "matched_character_id": result.matched_character_id,
    }


@mutation.field("updateNameRegistryEntry")
def resolve_update_name_registry_entry(
    _obj: object, info: GraphQLResolveInfo, id: int, ignored: bool
) -> CharacterNameCandidate:
    db = _db(info)
    candidate = db.get(CharacterNameCandidate, id)
    if candidate is None:
        raise _not_found("Name registry entry", id)
    candidate.ignored = ignored
    db.commit()
    db.refresh(candidate)
    _attach_matched_character_names(db, [candidate])
    return candidate


# ── ChapterTemporalMarker (Phase 12) ──────────────────────────────────────────
# No ObjectType() binding -- every field is a direct column, same reasoning
# as BookCharacter/ChapterCharacter below (no relation fields exposed).


@query.field("chapterTemporalMarker")
def resolve_chapter_temporal_marker(
    _obj: object, info: GraphQLResolveInfo, chapter_id: int
) -> ChapterTemporalMarker | None:
    return (
        _db(info)
        .query(ChapterTemporalMarker)
        .filter(ChapterTemporalMarker.chapter_id == chapter_id)
        .first()
    )


@query.field("temporalMarkers")
def resolve_temporal_markers(
    _obj: object, info: GraphQLResolveInfo, project_id: int
) -> list[ChapterTemporalMarker]:
    return (
        _db(info)
        .query(ChapterTemporalMarker)
        .filter(ChapterTemporalMarker.project_id == project_id)
        .order_by(ChapterTemporalMarker.calculated_start_day)
        .all()
    )


def _recalculate_and_refresh(db: Session, marker: ChapterTemporalMarker) -> None:
    """Recalculate the marker's chapter; calculation errors persist on the
    marker itself rather than failing the mutation -- matches REST's own
    _recalculate_and_refresh (routes/temporal_markers.py) exactly, reused
    here as the same behavior, not just the same name."""
    try:
        recalculate_chapter(db, cast(int, marker.chapter_id))
    except TemporalCalculationError:
        pass
    db.commit()
    db.refresh(marker)


@mutation.field("createTemporalMarker")
def resolve_create_temporal_marker(
    _obj: object, info: GraphQLResolveInfo, chapter_id: int, input: dict[str, object]
) -> ChapterTemporalMarker:
    db = _db(info)
    chapter_obj = db.get(Chapter, chapter_id)
    if chapter_obj is None:
        raise _not_found("Chapter", chapter_id)

    existing = (
        db.query(ChapterTemporalMarker)
        .filter(ChapterTemporalMarker.chapter_id == chapter_id)
        .first()
    )
    if existing is not None:
        raise GraphQLError(f"Chapter {chapter_id} already has a temporal marker")

    book_obj = db.get(Book, chapter_obj.book_id)
    if book_obj is None:
        raise _not_found("Book", cast(int, chapter_obj.book_id))

    new_marker = ChapterTemporalMarker(
        chapter_id=chapter_id,
        book_id=book_obj.id,
        project_id=book_obj.project_id,
        series_id=book_obj.series_id,
        temporal_relation=input.get("temporal_relation"),
        relation_type=input["relation_type"],
        relation_target_chapter_id=input.get("relation_target_chapter_id"),
        relation_target_event_id=input.get("relation_target_event_id"),
        duration=input.get("duration"),
        duration_value=input.get("duration_value"),
        duration_unit=input.get("duration_unit"),
        chapter_duration_value=input.get("chapter_duration_value"),
        chapter_duration_unit=input.get("chapter_duration_unit"),
        precision=input.get("precision"),
        confidence=input.get("confidence"),
        evidence_quote=input.get("evidence_quote"),
        source=input.get("source") or "user",
        notes=input.get("notes"),
    )

    errors = validate_temporal_marker(db, new_marker)
    if errors:
        raise GraphQLError("; ".join(errors))

    db.add(new_marker)
    db.commit()
    _recalculate_and_refresh(db, new_marker)
    return new_marker


def _apply_marker_update(db_marker: ChapterTemporalMarker, update: dict[str, object]) -> None:
    """Explicit field checks, no setattr loop -- matches REST's own
    _apply_marker_update (routes/temporal_markers.py) field-by-field."""
    if update.get("clear_relation_target"):
        db_marker.relation_target_chapter_id = None
        db_marker.relation_target_event_id = None
    if update.get("temporal_relation") is not None:
        db_marker.temporal_relation = update["temporal_relation"]
    if update.get("relation_type") is not None:
        db_marker.relation_type = update["relation_type"]
    if update.get("relation_target_chapter_id") is not None:
        db_marker.relation_target_chapter_id = update["relation_target_chapter_id"]
        db_marker.relation_target_event_id = None
    if update.get("relation_target_event_id") is not None:
        db_marker.relation_target_event_id = update["relation_target_event_id"]
        db_marker.relation_target_chapter_id = None
    if update.get("duration") is not None:
        db_marker.duration = update["duration"]
    if update.get("duration_value") is not None:
        db_marker.duration_value = update["duration_value"]
    if update.get("duration_unit") is not None:
        db_marker.duration_unit = update["duration_unit"]
    if update.get("chapter_duration_value") is not None:
        db_marker.chapter_duration_value = update["chapter_duration_value"]
    if update.get("chapter_duration_unit") is not None:
        db_marker.chapter_duration_unit = update["chapter_duration_unit"]
    if update.get("precision") is not None:
        db_marker.precision = update["precision"]
    if update.get("confidence") is not None:
        db_marker.confidence = update["confidence"]
    if update.get("evidence_quote") is not None:
        db_marker.evidence_quote = update["evidence_quote"]
    if update.get("source") is not None:
        db_marker.source = update["source"]
    if update.get("notes") is not None:
        db_marker.notes = update["notes"]


@mutation.field("updateTemporalMarker")
def resolve_update_temporal_marker(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> ChapterTemporalMarker:
    db = _db(info)
    db_marker = db.get(ChapterTemporalMarker, id)
    if db_marker is None:
        raise _not_found("Temporal marker", id)

    _apply_marker_update(db_marker, input)

    errors = validate_temporal_marker(db, db_marker)
    if errors:
        db.rollback()
        raise GraphQLError("; ".join(errors))

    db.commit()
    _recalculate_and_refresh(db, db_marker)
    return db_marker


@mutation.field("deleteTemporalMarker")
def resolve_delete_temporal_marker(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    db_marker = db.get(ChapterTemporalMarker, id)
    if db_marker is None:
        raise _not_found("Temporal marker", id)
    db.delete(db_marker)
    db.commit()
    return True


# ── TimelineEvent (Phase 12) ──────────────────────────────────────────────────
# No ObjectType() binding -- every field is a direct column, same reasoning
# as ChapterTemporalMarker above.


@query.field("timelineEvents")
def resolve_timeline_events(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int,
    series_id: int | None = None,
    book_id: int | None = None,
) -> list[TimelineEvent]:
    db = _db(info)
    events_query = db.query(TimelineEvent).filter(TimelineEvent.project_id == project_id)
    if series_id is not None:
        events_query = events_query.filter(TimelineEvent.series_id == series_id)
    if book_id is not None:
        events_query = events_query.join(
            Chapter, TimelineEvent.source_chapter_id == Chapter.id
        ).filter(Chapter.book_id == book_id)
    return events_query.order_by(TimelineEvent.calculated_day).all()


@query.field("timelineEvent")
def resolve_timeline_event(_obj: object, info: GraphQLResolveInfo, id: int) -> TimelineEvent | None:
    return _db(info).query(TimelineEvent).filter(TimelineEvent.id == id).first()


@mutation.field("createTimelineEvent")
def resolve_create_timeline_event(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> TimelineEvent:
    db = _db(info)
    project_id = cast(int, input["project_id"])
    if db.get(Project, project_id) is None:
        raise _not_found("Project", project_id)

    new_event = TimelineEvent(
        project_id=project_id,
        series_id=input.get("series_id"),
        name=input["name"],
        description=input.get("description"),
        calculated_day=input.get("calculated_day"),
        is_anchor=input.get("is_anchor", False),
        source_chapter_id=input.get("source_chapter_id"),
    )
    db.add(new_event)
    db.commit()
    db.refresh(new_event)
    return new_event


@mutation.field("updateTimelineEvent")
def resolve_update_timeline_event(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> TimelineEvent:
    db = _db(info)
    event = db.query(TimelineEvent).filter(TimelineEvent.id == id).first()
    if event is None:
        raise _not_found("Timeline event", id)

    if input.get("name") is not None:
        event.name = input["name"]
    if input.get("description") is not None:
        event.description = input["description"]
    if input.get("series_id") is not None:
        event.series_id = input["series_id"]
    if input.get("calculated_day") is not None:
        event.calculated_day = input["calculated_day"]
    if input.get("is_anchor") is not None:
        event.is_anchor = input["is_anchor"]
    if input.get("source_chapter_id") is not None:
        event.source_chapter_id = input["source_chapter_id"]

    db.commit()
    db.refresh(event)
    return event


@mutation.field("deleteTimelineEvent")
def resolve_delete_timeline_event(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    event = db.query(TimelineEvent).filter(TimelineEvent.id == id).first()
    if event is None:
        raise _not_found("Timeline event", id)
    # Foreign keys are not enforced, so refuse rather than strand these markers.
    dependents = (
        db.query(ChapterTemporalMarker.chapter_id)
        .filter(ChapterTemporalMarker.relation_target_event_id == event.id)
        .order_by(ChapterTemporalMarker.chapter_id)
        .all()
    )
    if dependents:
        listed = ", ".join(str(row.chapter_id) for row in dependents)
        raise GraphQLError(
            f"Cannot delete timeline event {id}: the timeline positions of these chapters "
            f"depend on it: {listed}. Change their temporal markers first."
        )
    db.delete(event)
    db.commit()
    return True


# ── Timeline computed views (Phase 13 -- see
# archive/graphql-poc-proposal.md "Phase 13: Timeline computed
# views"). Ported from routes/timeline.py, which kept these five endpoints
# on REST at first (Phase 12) as real aggregation/conflict-analysis logic,
# not thin field-selection wrappers -- revisited once TimelinePage.svelte's
# 7-call Promise.all made the round-trip-collapsing case concrete enough to
# outweigh the porting cost. Helpers below are a direct port of
# routes/timeline.py's own private functions, not a rewrite -- same
# grouping/aggregation logic, dicts instead of Pydantic models as the
# return shape (matching resolve_check_name_availability's precedent for
# non-ORM-backed GraphQL types). ──────────────────────────────────────────


def _placed_markers_query(db: Session, project_id: int, series_id: int | None, book_id: int | None):
    """Markers with a calculated position, joined to chapter and book."""
    marker_query = (
        db.query(ChapterTemporalMarker, Chapter, Book)
        .join(Chapter, ChapterTemporalMarker.chapter_id == Chapter.id)
        .join(Book, Chapter.book_id == Book.id)
        .filter(ChapterTemporalMarker.project_id == project_id)
        .filter(ChapterTemporalMarker.calculated_start_day.isnot(None))
    )
    if series_id:
        marker_query = marker_query.filter(ChapterTemporalMarker.series_id == series_id)
    if book_id:
        marker_query = marker_query.filter(ChapterTemporalMarker.book_id == book_id)
    return marker_query.order_by(ChapterTemporalMarker.calculated_start_day)


@query.field("chronologicalTimeline")
def resolve_chronological_timeline(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int,
    series_id: int | None = None,
    book_id: int | None = None,
) -> list[dict[str, object]]:
    """Chapters in story-time order, grouped by day (concurrent chapters together)."""
    results = _placed_markers_query(_db(info), project_id, series_id, book_id).all()

    timeline_by_day: dict[int, list[dict[str, object]]] = {}
    for marker, chapter, book in results:
        start_day = marker.calculated_start_day
        if start_day is None:
            continue
        timeline_by_day.setdefault(start_day, []).append(
            {
                "chapter_id": chapter.id,
                "book_id": book.id,
                "book_title": book.title,
                "chapter_title": chapter.title,
                "sequence": chapter.sequence,
                "calculated_start_day": start_day,
                "calculated_end_day": marker.calculated_end_day,
                "relation_type": marker.relation_type,
                "precision": marker.precision,
                "confidence": marker.confidence,
                "source": marker.source,
            }
        )

    return [{"day": day, "chapters": chapters} for day, chapters in sorted(timeline_by_day.items())]


@query.field("bookTemporalSpans")
def resolve_book_temporal_spans(
    _obj: object, info: GraphQLResolveInfo, project_id: int, series_id: int | None = None
) -> list[dict[str, object]]:
    """Aggregate per-book spans -- the outer lane bars of the series Gantt."""
    db = _db(info)
    results = _placed_markers_query(db, project_id, series_id, None).all()

    by_book: dict[int, dict[str, int]] = {}
    book_info: dict[int, Book] = {}
    for marker, _chapter, book in results:
        start = marker.calculated_start_day
        if start is None:
            continue
        end = marker.calculated_end_day if marker.calculated_end_day is not None else start
        book_info[book.id] = book
        if book.id not in by_book:
            by_book[book.id] = {"start": start, "end": end, "count": 1}
        else:
            span = by_book[book.id]
            span["start"] = min(span["start"], start)
            span["end"] = max(span["end"], end)
            span["count"] += 1

    spans: list[dict[str, object]] = []
    for book_id, span in by_book.items():
        book = book_info[book_id]
        total_chapters = db.query(Chapter).filter(Chapter.book_id == book_id).count()
        spans.append(
            {
                "book_id": book_id,
                "book_title": book.title,
                "series_number": book.series_number,
                "start_day": span["start"],
                "end_day": span["end"],
                "placed_chapter_count": span["count"],
                "total_chapter_count": total_chapters,
            }
        )
    spans.sort(key=lambda s: cast(int, s["start_day"]))
    return spans


def _collect_marker_errors(
    db: Session, markers: list[ChapterTemporalMarker], titles: dict[int, str]
) -> list[dict[str, object]]:
    """Calculation errors, missing positions, and broken references."""
    errors: list[dict[str, object]] = []
    for marker in markers:
        title = titles.get(marker.chapter_id)
        if marker.calculation_error:
            errors.append(
                {
                    "chapter_id": marker.chapter_id,
                    "chapter_title": title,
                    "type": "calculation_error",
                    "message": marker.calculation_error,
                }
            )
        elif marker.calculated_start_day is None:
            errors.append(
                {
                    "chapter_id": marker.chapter_id,
                    "chapter_title": title,
                    "type": "missing_calculation",
                    "message": "Chapter has no calculated timeline position",
                }
            )
        if marker.relation_target_chapter_id and not db.get(
            Chapter, marker.relation_target_chapter_id
        ):
            errors.append(
                {
                    "chapter_id": marker.chapter_id,
                    "chapter_title": title,
                    "type": "missing_reference",
                    "message": f"References deleted chapter {marker.relation_target_chapter_id}",
                }
            )
        if marker.relation_target_event_id and not db.get(
            TimelineEvent, marker.relation_target_event_id
        ):
            errors.append(
                {
                    "chapter_id": marker.chapter_id,
                    "chapter_title": title,
                    "type": "missing_reference",
                    "message": f"References deleted event {marker.relation_target_event_id}",
                }
            )
    return errors


def _collect_gap_warnings(
    markers: list[ChapterTemporalMarker], titles: dict[int, str], min_days: int
) -> list[dict[str, object]]:
    """Large story-time gaps between consecutively placed chapters."""
    warnings: list[dict[str, object]] = []
    placed = sorted(
        (m for m in markers if m.calculated_start_day is not None),
        key=lambda m: m.calculated_start_day or 0,
    )
    for current, nxt in zip(placed, placed[1:], strict=False):
        current_end = (
            current.calculated_end_day
            if current.calculated_end_day is not None
            else current.calculated_start_day
        )
        next_start = nxt.calculated_start_day
        if current_end is None or next_start is None:
            continue
        gap = next_start - current_end
        if gap > min_days:
            warnings.append(
                {
                    "chapter_id": nxt.chapter_id,
                    "chapter_title": titles.get(nxt.chapter_id),
                    "type": "large_gap",
                    "message": f"Large gap of {gap} days before this chapter",
                }
            )
    return warnings


def _collect_unmarked_warnings(
    db: Session, project_id: int, marked_chapter_ids: set[int]
) -> list[dict[str, object]]:
    """Chapters without any temporal marker."""
    warnings: list[dict[str, object]] = []
    all_chapters = db.query(Chapter).join(Book).filter(Book.project_id == project_id).all()
    for chapter in all_chapters:
        if chapter.id not in marked_chapter_ids:
            warnings.append(
                {
                    "chapter_id": chapter.id,
                    "chapter_title": chapter.title,
                    "type": "no_temporal_marker",
                    "message": f"Chapter '{chapter.title}' has no temporal marker",
                }
            )
    return warnings


@query.field("timelineConflicts")
def resolve_timeline_conflicts(
    _obj: object, info: GraphQLResolveInfo, project_id: int, gap_warning_days: int = 180
) -> dict[str, object]:
    """Continuity findings: calculation errors, broken references, missing
    markers, and suspicious gaps."""
    db = _db(info)
    markers = (
        db.query(ChapterTemporalMarker).filter(ChapterTemporalMarker.project_id == project_id).all()
    )

    chapter_ids = [m.chapter_id for m in markers]
    titles: dict[int, str] = {}
    if chapter_ids:
        for row in db.query(Chapter.id, Chapter.title).filter(Chapter.id.in_(chapter_ids)).all():
            titles[cast(int, row[0])] = cast(str, row[1])

    errors = _collect_marker_errors(db, markers, titles)
    warnings = _collect_gap_warnings(markers, titles, gap_warning_days)
    warnings.extend(_collect_unmarked_warnings(db, project_id, set(chapter_ids)))

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}


@query.field("unplacedChapters")
def resolve_unplaced_chapters(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int,
    series_id: int | None = None,
    book_id: int | None = None,
) -> list[dict[str, object]]:
    """The unplaced-chapter tray: chapters with no marker or a broken calculation."""
    chapter_query = (
        _db(info)
        .query(Chapter, Book, ChapterTemporalMarker)
        .join(Book, Chapter.book_id == Book.id)
        .outerjoin(ChapterTemporalMarker, Chapter.id == ChapterTemporalMarker.chapter_id)
        .filter(Book.project_id == project_id)
    )
    if series_id:
        chapter_query = chapter_query.filter(Book.series_id == series_id)
    if book_id:
        chapter_query = chapter_query.filter(Book.id == book_id)
    rows = chapter_query.order_by(Book.series_number, Chapter.sequence).all()

    unplaced: list[dict[str, object]] = []
    for chapter, book, marker in rows:
        if marker is None:
            reason, error = "no_marker", None
        elif marker.calculation_error or marker.calculated_start_day is None:
            reason, error = "calculation_error", marker.calculation_error
        else:
            continue
        unplaced.append(
            {
                "chapter_id": chapter.id,
                "book_id": book.id,
                "book_title": book.title,
                "chapter_title": chapter.title,
                "sequence": chapter.sequence,
                "reason": reason,
                "calculation_error": error,
            }
        )
    return unplaced


@mutation.field("recalculateTimeline")
def resolve_recalculate_timeline(
    _obj: object, info: GraphQLResolveInfo, project_id: int
) -> dict[str, object]:
    """Re-run the timeline solver across a whole project's relation graph."""
    db = _db(info)
    result = recalculate_project_timeline(db, project_id)
    db.commit()
    return {
        "message": "Timeline recalculation complete",
        "success_count": result.success_count,
        "error_count": result.error_count,
        "errors": [{"chapter_id": e["chapter_id"], "error": e["error"]} for e in result.errors],
    }


# ── BookCharacter / ChapterCharacter (Phase 10) ──────────────────────────────
# No ObjectType() bindings -- neither type has a custom field resolver
# (no relations exposed), same reasoning as Act in Phase 8.


@query.field("bookCharacters")
def resolve_book_characters(
    _obj: object, info: GraphQLResolveInfo, book_id: int
) -> list[BookCharacter]:
    return _db(info).query(BookCharacter).filter(BookCharacter.book_id == book_id).all()


@query.field("chapterCharacters")
def resolve_chapter_characters(
    _obj: object, info: GraphQLResolveInfo, chapter_id: int
) -> list[ChapterCharacter]:
    return _db(info).query(ChapterCharacter).filter(ChapterCharacter.chapter_id == chapter_id).all()


@query.field("chapterCharactersBatch")
def resolve_chapter_characters_batch(
    _obj: object, info: GraphQLResolveInfo, chapter_ids: list[str]
) -> list[ChapterCharacter]:
    # chapter_ids arrives as list[str] -- GraphQL's ID scalar delivers str
    # regardless of type hints (same as Lore's loreDocumentsByIds).
    id_ints = [int(cid) for cid in chapter_ids]
    return _db(info).query(ChapterCharacter).filter(ChapterCharacter.chapter_id.in_(id_ints)).all()


# ── Project + Book mutations (Phase 6, mutations pass) ──────────────────────
# ORM logic written directly, same reasoning as Lore's Phase 2: create/
# update/delete here are a handful of field assignments plus db.commit(),
# not algorithmically interesting enough to justify reuse, and REST's
# write endpoints aren't callable directly anyway (FastAPI route
# functions, not plain functions Ariadne resolvers could call).


@mutation.field("createProject")
def resolve_create_project(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> Project:
    db = _db(info)
    proj = Project(title=input["title"], description=input.get("description"))
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj


@mutation.field("updateProject")
def resolve_update_project(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Project:
    db = _db(info)
    proj = db.query(Project).filter(Project.id == id).first()
    if proj is None:
        raise _not_found("Project", id)
    # Full-replace PUT, matching REST's update_project exactly: both
    # fields always overwritten, not a partial update.
    proj.title = input["title"]
    proj.description = input.get("description")
    db.commit()
    db.refresh(proj)
    return proj


@mutation.field("deleteProject")
def resolve_delete_project(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    proj = db.query(Project).filter(Project.id == id).first()
    if proj is None:
        raise _not_found("Project", id)
    db.delete(proj)
    db.commit()
    return True


@mutation.field("createBook")
def resolve_create_book(_obj: object, info: GraphQLResolveInfo, input: dict[str, object]) -> Book:
    db = _db(info)
    new_book = Book(
        project_id=input["project_id"],
        title=input["title"],
        synopsis=input.get("synopsis"),
        dedication=input.get("dedication"),
        word_count=input["word_count"],
        series_id=input.get("series_id"),
        series_number=input.get("series_number"),
        asin=input.get("asin"),
        isbn=input.get("isbn"),
        goodreads_id=input.get("goodreads_id"),
        published_date=input.get("published_date"),
        publish_to_web=input["publish_to_web"],
        age_rating=input.get("age_rating"),
        genres=input.get("genres"),
    )
    db.add(new_book)
    db.commit()
    db.refresh(new_book)
    return new_book


@mutation.field("updateBook")
def resolve_update_book(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Book:
    db = _db(info)
    book_obj = db.query(Book).filter(Book.id == id).first()
    if book_obj is None:
        raise _not_found("Book", id)

    # Matches REST's update_book (routes/books.py) exactly: title and the
    # metadata fields are always overwritten (even to null/false), while
    # wordCount/seriesId/seriesNumber only apply when explicitly non-null
    # -- REST's own _apply_optional_book_fields quirk, inherited rather
    # than fixed (parity, not a redesign pass -- same stance Lore's Phase
    # 2 took on inherited REST gaps).
    book_obj.title = input["title"]
    book_obj.synopsis = input.get("synopsis")
    book_obj.dedication = input.get("dedication")
    book_obj.asin = input.get("asin")
    book_obj.isbn = input.get("isbn")
    book_obj.goodreads_id = input.get("goodreads_id")
    book_obj.published_date = input.get("published_date")
    book_obj.publish_to_web = bool(input.get("publish_to_web"))
    book_obj.age_rating = input.get("age_rating")
    book_obj.genres = input.get("genres")

    if input.get("word_count") is not None:
        book_obj.word_count = input["word_count"]
    if input.get("series_id") is not None:
        book_obj.series_id = input["series_id"]
    if input.get("series_number") is not None:
        book_obj.series_number = input["series_number"]

    db.commit()
    db.refresh(book_obj)
    return book_obj


@mutation.field("deleteBook")
def resolve_delete_book(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    book_obj = db.query(Book).filter(Book.id == id).first()
    if book_obj is None:
        raise _not_found("Book", id)
    delete_old_cover_image(book_obj.cover_image, book_obj.cover_image_thumbnail)
    db.delete(book_obj)
    db.commit()
    return True


@mutation.field("createSeries")
def resolve_create_series(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> Series:
    db = _db(info)
    new_series = Series(
        project_id=input["project_id"],
        title=input["title"],
        description=input.get("description"),
        genres=input.get("genres"),
        rating=input.get("rating"),
    )
    db.add(new_series)
    db.commit()
    db.refresh(new_series)
    return new_series


@mutation.field("updateSeries")
def resolve_update_series(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Series:
    db = _db(info)
    series_obj = db.query(Series).filter(Series.id == id).first()
    if series_obj is None:
        raise _not_found("Series", id)
    # Uniform skip-if-none partial update, matching REST's update_series
    # exactly -- unlike Book, there are no always-overwrite fields here.
    if input.get("title") is not None:
        series_obj.title = input["title"]
    if input.get("description") is not None:
        series_obj.description = input["description"]
    if input.get("genres") is not None:
        series_obj.genres = input["genres"]
    if input.get("rating") is not None:
        series_obj.rating = input["rating"]
    db.commit()
    db.refresh(series_obj)
    return series_obj


@mutation.field("deleteSeries")
def resolve_delete_series(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    series_obj = db.query(Series).filter(Series.id == id).first()
    if series_obj is None:
        raise _not_found("Series", id)
    # REST's delete_series (routes/series.py) doesn't clean up the cover
    # image file either -- matched here rather than fixed, same parity
    # stance as everywhere else in this phase.
    db.delete(series_obj)
    db.commit()
    return True


# ── Character mutations (Phase 7, bite 2 -- see
# archive/graphql-poc-proposal.md "Phase 7: Character") ───────────
#
# First mutations outside Lore to trigger embedding/FTS side effects.
# Reuses exactly the split Lore's Phase 2 established: embed_character is
# async (calls Ollama) and fire-and-forget via _fire_and_forget();
# index_character_fts is synchronous (local FTS5, no network call) and
# called inline, no deferral needed. Same reasoning, not reinvented.


def _delete_character_portrait_file(portrait_path: str | None) -> None:
    # routes/characters.py has an equivalent (_delete_portrait_file), but
    # it's underscore-prefixed -- module-private by convention. At 4 lines,
    # duplicating is cheaper and less surprising than importing a private
    # name across modules, unlike Book's delete_old_cover_image (already
    # public, already multi-file, worth actually sharing).
    if not portrait_path:
        return
    path = Path(portrait_path)
    if path.exists():
        path.unlink(missing_ok=True)


@mutation.field("createCharacter")
def resolve_create_character(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> Character:
    db = _db(info)
    new_character = Character(
        project_id=input["project_id"],
        name=input["name"],
        aliases=input.get("aliases"),
        description=input.get("description"),
        skip_in_character_finder=input["skip_in_character_finder"],
    )
    db.add(new_character)
    db.commit()
    db.refresh(new_character)
    if new_character.description:
        _fire_and_forget(embed_character(new_character.id, new_character.description))
    index_character_fts(
        new_character.id,
        new_character.name,
        new_character.aliases,
        new_character.description,
        new_character.project_id,
    )
    return new_character


@mutation.field("updateCharacter")
def resolve_update_character(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Character:
    db = _db(info)
    character_obj = db.query(Character).filter(Character.id == id).first()
    if character_obj is None:
        raise _not_found("Character", id)

    # Matches REST's update_character exactly: name/aliases/description/
    # skipInCharacterFinder/isFavourite always overwritten (even to null/
    # false), portraitX/Y/Zoom only applied when explicitly provided.
    new_description = input.get("description")
    description_changed = character_obj.description != new_description
    character_obj.name = input["name"]
    character_obj.aliases = input.get("aliases")
    character_obj.description = new_description
    character_obj.skip_in_character_finder = input["skip_in_character_finder"]
    character_obj.is_favourite = input["is_favourite"]
    if input.get("portrait_x") is not None:
        character_obj.portrait_x = input["portrait_x"]
    if input.get("portrait_y") is not None:
        character_obj.portrait_y = input["portrait_y"]
    if input.get("portrait_zoom") is not None:
        character_obj.portrait_zoom = input["portrait_zoom"]

    db.commit()
    db.refresh(character_obj)

    if description_changed and character_obj.description:
        _fire_and_forget(embed_character(character_obj.id, character_obj.description))
    index_character_fts(
        character_obj.id,
        character_obj.name,
        character_obj.aliases,
        character_obj.description,
        character_obj.project_id,
    )
    return character_obj


@mutation.field("deleteCharacter")
def resolve_delete_character(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    character_obj = db.query(Character).filter(Character.id == id).first()
    if character_obj is None:
        raise _not_found("Character", id)
    _delete_character_portrait_file(character_obj.portrait_image)
    character_id = character_obj.id
    db.delete(character_obj)
    db.commit()
    _fire_and_forget(delete_character_embedding(character_id))
    delete_character_fts(character_id)
    return True


@mutation.field("createAct")
def resolve_create_act(_obj: object, info: GraphQLResolveInfo, input: dict[str, object]) -> Act:
    db = _db(info)
    # Matches REST's create_act exactly: explicit existence check with a
    # clear error, rather than relying on a raw FK-constraint failure.
    book = db.query(Book).filter(Book.id == input["book_id"]).first()
    if book is None:
        raise _not_found("Book", cast(int, input["book_id"]))
    new_act = Act(
        book_id=input["book_id"],
        title=input["title"],
        sequence=input["sequence"],
        starts_at_chapter=input["starts_at_chapter"],
        description=input.get("description"),
    )
    db.add(new_act)
    db.commit()
    db.refresh(new_act)
    return new_act


@mutation.field("updateAct")
def resolve_update_act(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Act:
    db = _db(info)
    act_obj = db.query(Act).filter(Act.id == id).first()
    if act_obj is None:
        raise _not_found("Act", id)
    # Uniform skip-if-none partial update, matching REST's update_act
    # exactly -- same shape as Series, no always-overwrite fields.
    if input.get("title") is not None:
        act_obj.title = input["title"]
    if input.get("sequence") is not None:
        act_obj.sequence = input["sequence"]
    if input.get("starts_at_chapter") is not None:
        act_obj.starts_at_chapter = input["starts_at_chapter"]
    if input.get("description") is not None:
        act_obj.description = input["description"]
    db.commit()
    db.refresh(act_obj)
    return act_obj


@mutation.field("deleteAct")
def resolve_delete_act(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    act_obj = db.query(Act).filter(Act.id == id).first()
    if act_obj is None:
        raise _not_found("Act", id)
    db.delete(act_obj)
    db.commit()
    return True


# ── Chapter mutations (Phase 9, bite 2) ──────────────────────────────────────
#
# The real risk this phase exists to isolate: update_book_word_count and
# reorder_chapter_sequence (both imported directly from routes/chapters.py
# rather than reimplemented -- real, non-trivial logic, same reuse
# precedent as delete_old_cover_image/build_folder_path, unlike
# Character's tiny 4-line _delete_portrait_file which was cheaper to
# duplicate than import). Both functions already commit their own
# changes, matching REST's exact two-commit sequence (chapter first,
# then the book's recomputed word_count) rather than trying to fold
# everything into one transaction.


@mutation.field("createChapter")
def resolve_create_chapter(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> Chapter:
    db = _db(info)
    content = cast(str | None, input.get("content"))
    new_chapter = Chapter(
        sequence=input["sequence"],
        title=input["title"],
        content=smarten_quotes(content) if content else content,
        word_count=input["word_count"],
        book_id=input["book_id"],
    )
    db.add(new_chapter)
    db.commit()
    db.refresh(new_chapter)
    update_book_word_count(db, cast(int, new_chapter.book_id))
    if new_chapter.content:
        _fire_and_forget(embed_chapter(new_chapter.id, new_chapter.content))
        index_chapter_fts(
            new_chapter.id, new_chapter.title, new_chapter.content, new_chapter.book_id
        )
    return new_chapter


@mutation.field("updateChapter")
def resolve_update_chapter(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> Chapter:
    db = _db(info)
    chapter_obj = db.query(Chapter).filter(Chapter.id == id).first()
    if chapter_obj is None:
        raise _not_found("Chapter", id)

    # Reorder using the OLD sequence, before it's overwritten below --
    # matches REST's update_chapter ordering exactly (reorder happens
    # first, using db_chapter.sequence's pre-update value).
    new_sequence = input.get("sequence")
    if new_sequence is not None and chapter_obj.sequence != new_sequence:
        reorder_chapter_sequence(
            db,
            id,
            cast(int, chapter_obj.book_id),
            cast(int, chapter_obj.sequence),
            cast(int, new_sequence),
        )

    word_count_changed = False
    content_changed = False
    if new_sequence is not None:
        chapter_obj.sequence = new_sequence
    if input.get("title") is not None:
        chapter_obj.title = input["title"]
    if input.get("content") is not None:
        chapter_obj.content = smarten_quotes(cast(str, input["content"]))
        content_changed = True
    if input.get("word_count") is not None:
        chapter_obj.word_count = input["word_count"]
        word_count_changed = True

    db.commit()
    db.refresh(chapter_obj)

    if word_count_changed:
        update_book_word_count(db, cast(int, chapter_obj.book_id))
    if content_changed and chapter_obj.content:
        _fire_and_forget(embed_chapter(chapter_obj.id, chapter_obj.content))
        index_chapter_fts(
            chapter_obj.id, chapter_obj.title, chapter_obj.content, chapter_obj.book_id
        )
    return chapter_obj


def _detach_chapter_from_timeline(db: Session, chapter_id: int) -> list[int]:
    """Remove temporal references to a chapter that is about to be deleted.

    Refuses if another chapter is positioned explicitly against it. Returns the
    chapters that followed it implicitly (AFTER_PREVIOUS), to recalculate once
    it is gone. Foreign keys are not enforced, so nothing else cleans these up.
    """
    dependents = [m for m in find_dependent_markers(db, chapter_id) if m.chapter_id != chapter_id]
    explicit = sorted(
        {m.chapter_id for m in dependents if m.relation_target_chapter_id == chapter_id}
    )
    if explicit:
        titles = db.query(Chapter.id, Chapter.title).filter(Chapter.id.in_(explicit)).all()
        listed = ", ".join(f"{row.id} ({row.title})" for row in titles)
        raise GraphQLError(
            f"Cannot delete chapter {chapter_id}: the timeline positions of these chapters "
            f"depend on it: {listed}. Change their temporal markers first."
        )
    db.query(ChapterTemporalMarker).filter(ChapterTemporalMarker.chapter_id == chapter_id).delete()
    db.query(TimelineEvent).filter(TimelineEvent.source_chapter_id == chapter_id).update(
        {TimelineEvent.source_chapter_id: None}
    )
    return [m.chapter_id for m in dependents]


@mutation.field("deleteChapter")
def resolve_delete_chapter(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    chapter_obj = db.query(Chapter).filter(Chapter.id == id).first()
    if chapter_obj is None:
        raise _not_found("Chapter", id)
    book_id = cast(int, chapter_obj.book_id)
    chapter_id = chapter_obj.id
    followers = _detach_chapter_from_timeline(db, chapter_id)
    # Unlike an UPDATE, a DELETE never fires store_chapter_history -- snapshot
    # here so a chapter's last content is never unrecoverable, and so any
    # edition manifest (edition_chapters) referencing this chapter can still
    # resolve its content after deletion.
    if chapter_obj.content is not None:
        db.add(
            ChapterHistory(
                chapter_id=chapter_obj.id,
                sequence=chapter_obj.sequence,
                book_id=chapter_obj.book_id,
                title=chapter_obj.title,
                content=chapter_obj.content,
                word_count=chapter_obj.word_count,
            )
        )
    db.delete(chapter_obj)
    db.commit()
    for follower_id in followers:
        try:
            recalculate_chapter(db, follower_id)
        except TemporalCalculationError:
            pass  # stored on the follower's marker
    db.commit()
    update_book_word_count(db, book_id)
    _fire_and_forget(delete_chapter_embedding(chapter_id))
    delete_chapter_fts(chapter_id)
    return True


# ── BookCharacter / ChapterCharacter mutations (Phase 10) ────────────────────
# Error messages match REST's literal text ("Book-character relationship
# not found", etc.) rather than _not_found()'s "{kind} {id} not found"
# format -- routes/books.py and routes/chapter_characters.py don't
# identify the relationship by its own id in these messages (callers
# address it by book_id/character_id pairs, not a relationship id), so
# matching their exact wording is the honest parity choice here.


@mutation.field("addCharacterToBook")
def resolve_add_character_to_book(
    _obj: object, info: GraphQLResolveInfo, book_id: int, input: dict[str, object]
) -> BookCharacter:
    db = _db(info)
    book_obj = db.query(Book).filter(Book.id == book_id).first()
    if book_obj is None:
        raise _not_found("Book", book_id)
    character_id = input["character_id"]
    character_obj = db.query(Character).filter(Character.id == character_id).first()
    if character_obj is None:
        raise _not_found("Character", cast(int, character_id))
    existing = (
        db.query(BookCharacter)
        .filter(BookCharacter.book_id == book_id, BookCharacter.character_id == character_id)
        .first()
    )
    if existing is not None:
        raise GraphQLError("This character is already associated with this book")
    new_link = BookCharacter(
        book_id=book_id,
        character_id=character_id,
        role=input.get("role"),
        notes=input.get("notes"),
    )
    db.add(new_link)
    db.commit()
    db.refresh(new_link)
    return new_link


@mutation.field("updateBookCharacterRole")
def resolve_update_book_character_role(
    _obj: object,
    info: GraphQLResolveInfo,
    book_id: int,
    character_id: int,
    input: dict[str, object],
) -> BookCharacter:
    db = _db(info)
    link = (
        db.query(BookCharacter)
        .filter(BookCharacter.book_id == book_id, BookCharacter.character_id == character_id)
        .first()
    )
    if link is None:
        raise GraphQLError("Book-character relationship not found")
    # Full replace, matching REST's update_book_character exactly -- both
    # role and notes always overwritten, not skip-if-none. Calling this
    # with only `role` clears any existing `notes`, same as REST already
    # does (checked routes/books.py's route body before writing this).
    link.role = input.get("role")
    link.notes = input.get("notes")
    db.commit()
    db.refresh(link)
    return link


@mutation.field("removeCharacterFromBook")
def resolve_remove_character_from_book(
    _obj: object, info: GraphQLResolveInfo, book_id: int, character_id: int
) -> bool:
    db = _db(info)
    link = (
        db.query(BookCharacter)
        .filter(BookCharacter.book_id == book_id, BookCharacter.character_id == character_id)
        .first()
    )
    if link is None:
        raise GraphQLError("Book-character relationship not found")
    db.delete(link)
    db.commit()
    return True


@mutation.field("addCharacterToChapter")
def resolve_add_character_to_chapter(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> ChapterCharacter:
    db = _db(info)
    chapter_id = input["chapter_id"]
    character_id = input["character_id"]
    chapter_obj = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if chapter_obj is None:
        raise _not_found("Chapter", cast(int, chapter_id))
    character_obj = db.query(Character).filter(Character.id == character_id).first()
    if character_obj is None:
        raise _not_found("Character", cast(int, character_id))
    existing = (
        db.query(ChapterCharacter)
        .filter(
            ChapterCharacter.chapter_id == chapter_id,
            ChapterCharacter.character_id == character_id,
        )
        .first()
    )
    if existing is not None:
        raise GraphQLError("This character is already associated with this chapter")
    new_link = ChapterCharacter(
        chapter_id=chapter_id,
        character_id=character_id,
        notes=input.get("notes"),
    )
    db.add(new_link)
    db.commit()
    db.refresh(new_link)
    return new_link


@mutation.field("removeCharacterFromChapter")
def resolve_remove_character_from_chapter(
    _obj: object, info: GraphQLResolveInfo, chapter_id: int, character_id: int
) -> bool:
    db = _db(info)
    link = (
        db.query(ChapterCharacter)
        .filter(
            ChapterCharacter.chapter_id == chapter_id,
            ChapterCharacter.character_id == character_id,
        )
        .first()
    )
    if link is None:
        raise GraphQLError("Chapter-character relationship not found")
    db.delete(link)
    db.commit()
    return True


def _child_fields(selection_set: SelectionSetNode | None) -> dict[str, FieldNode]:
    """Direct child field nodes of a GraphQL selection set, keyed by name.
    Ignores fragment spreads/inline fragments -- this schema's queries
    don't use them, and matching REST's exact eager-load shape (a fixed,
    known tree) doesn't need general fragment support."""
    if selection_set is None:
        return {}
    return {
        selection.name.value: selection
        for selection in selection_set.selections
        if isinstance(selection, FieldNode)
    }


def _lore_folder_eager_load_options(
    selection_set: SelectionSetNode | None,
) -> list[Load]:
    """Match a GraphQL selection set's shape with selectinload options for
    LoreFolder.documents/subfolders -- the "selectinload experiment" from
    the proposal doc's benchmarking follow-up. A query that doesn't select
    `documents`/`subfolders` gets none of this (stays a single query,
    same as before); one that does gets batched eager loads instead of
    per-folder N+1, recursing to match however deep the query actually
    goes (mirrors REST's fixed-depth selectinload in
    api/routes/lore_folders.py, but only for what was actually asked)."""
    fields = _child_fields(selection_set)
    options: list[Load] = []
    if "documents" in fields:
        options.append(selectinload(LoreFolder.documents))
    if "subfolders" in fields:
        nested = _lore_folder_eager_load_options(fields["subfolders"].selection_set)
        subfolders_option = selectinload(LoreFolder.subfolders)
        options.append(subfolders_option.options(*nested) if nested else subfolders_option)
    return options


@query.field("loreFolders")
def resolve_lore_folders(
    _obj: object, info: GraphQLResolveInfo, project_id: int
) -> list[LoreFolder]:
    folder_query = (
        _db(info)
        .query(LoreFolder)
        .filter(LoreFolder.project_id == project_id, LoreFolder.parent_folder_id.is_(None))
    )
    eager_options = _lore_folder_eager_load_options(info.field_nodes[0].selection_set)
    if eager_options:
        folder_query = folder_query.options(*eager_options)
    return folder_query.order_by(LoreFolder.position, LoreFolder.name).all()


@query.field("loreFoldersFlat")
def resolve_lore_folders_flat(
    _obj: object, info: GraphQLResolveInfo, project_id: int
) -> list[LoreFolder]:
    return (
        _db(info)
        .query(LoreFolder)
        .filter(LoreFolder.project_id == project_id)
        .order_by(LoreFolder.position, LoreFolder.name)
        .all()
    )


@query.field("loreDocuments")
def resolve_lore_documents(
    _obj: object,
    info: GraphQLResolveInfo,
    project_id: int,
    folder_id: int | None = None,
    include_archived: bool = False,
    skip: int = 0,
    limit: int | None = None,
) -> list[LoreDocument]:
    doc_query = _db(info).query(LoreDocument).filter(LoreDocument.project_id == project_id)
    if folder_id is not None:
        doc_query = doc_query.filter(LoreDocument.folder_id == folder_id)
    if not include_archived:
        doc_query = doc_query.filter(LoreDocument.is_archived.is_(False))
    doc_query = doc_query.order_by(LoreDocument.position, LoreDocument.title).offset(skip)
    if limit is not None:
        doc_query = doc_query.limit(limit)
    return doc_query.all()


@query.field("loreFolder")
def resolve_lore_folder(_obj: object, info: GraphQLResolveInfo, id: int) -> LoreFolder | None:
    return _db(info).query(LoreFolder).filter(LoreFolder.id == id).first()


@query.field("loreDocument")
def resolve_lore_document(_obj: object, info: GraphQLResolveInfo, id: int) -> LoreDocument | None:
    return _db(info).query(LoreDocument).filter(LoreDocument.id == id).first()


@query.field("loreDocumentsByIds")
def resolve_lore_documents_by_ids(
    _obj: object, info: GraphQLResolveInfo, ids: list[str]
) -> list[LoreDocument]:
    # ids arrives as list[str] -- GraphQL's ID scalar delivers str
    # regardless of type hints (confirmed live during Phase 2's
    # deleteLoreDocument bug). Explicit int conversion rather than
    # trusting .in_() to coerce the way `==` does elsewhere in this file.
    id_ints = [int(doc_id) for doc_id in ids]
    return _db(info).query(LoreDocument).filter(LoreDocument.id.in_(id_ints)).all()


@query.field("searchLore")
def resolve_search_lore(
    _obj: object, info: GraphQLResolveInfo, project_id: int, query: str, limit: int = 20
) -> list[dict[str, object]]:
    # Reuses the REST search endpoint's function directly (relevance scoring
    # and snippet extraction aren't worth a second implementation) -- see
    # the proposal doc's now-resolved "avoid duplicating searchLore" question.
    return search_lore_content(project_id=project_id, db=_db(info), query=query, limit=limit)


@query.field("wikilinkTargets")
def resolve_wikilink_targets(
    _obj: object, info: GraphQLResolveInfo, project_id: int
) -> dict[str, object]:
    """The unified id/title index [[...]] resolution and editor autocomplete
    both need (see docs/architecture/wiki-links-and-editor-plan.md) --
    no REST equivalent, nothing needed one before. Deliberately unbounded
    (no limit/skip): a paginated cap here would silently break resolution
    past the page size, same reasoning as loreDocuments' nullable-no-default
    limit."""
    db = _db(info)
    lore_documents = (
        db.query(LoreDocument.id, LoreDocument.title)
        .filter(LoreDocument.project_id == project_id)
        .all()
    )
    characters = (
        db.query(Character.id, Character.name).filter(Character.project_id == project_id).all()
    )
    chapters = (
        db.query(Chapter.id, Chapter.title, Chapter.book_id)
        .join(Book, Chapter.book_id == Book.id)
        .filter(Book.project_id == project_id)
        .all()
    )
    return {
        "lore_documents": [{"id": lid, "title": title} for lid, title in lore_documents],
        "characters": [{"id": cid, "name": name} for cid, name in characters],
        "chapters": [
            {"id": chid, "title": title, "book_id": book_id} for chid, title, book_id in chapters
        ],
    }


@lore_folder.field("documents")
def resolve_folder_documents(
    folder: LoreFolder, _info: GraphQLResolveInfo, include_archived: bool = False
) -> list[LoreDocument]:
    # Plain attribute access, not a fresh query: resolve_lore_folders has
    # already selectinload'd this whenever `documents` was requested (see
    # _lore_folder_eager_load_options), so folder.documents is already in
    # memory -- SQLAlchemy relationships work transparently either way,
    # but only this way avoids re-querying data that's already loaded.
    # The eager load doesn't pre-filter archived state, so that (and
    # sorting, since selectinload doesn't preserve REST's ORDER BY) happens
    # here in Python instead of SQL.
    documents = [doc for doc in folder.documents if include_archived or not doc.is_archived]
    documents.sort(key=lambda doc: (doc.position or 0, doc.title))
    return documents


@lore_folder.field("documentCount")
def resolve_document_count(folder: LoreFolder, info: GraphQLResolveInfo) -> int:
    return (
        _db(info)
        .query(LoreDocument)
        .filter(LoreDocument.folder_id == folder.id, LoreDocument.is_archived.is_(False))
        .count()
    )


@lore_folder.field("path")
def resolve_folder_path(folder: LoreFolder, info: GraphQLResolveInfo) -> str:
    return build_folder_path(folder.id, _db(info))


@lore_document.field("contentPreview")
def resolve_content_preview(document: LoreDocument, _info: GraphQLResolveInfo) -> str | None:
    if not document.content:
        return None
    return document.content[:_CONTENT_PREVIEW_LENGTH]


# ── Mutations (Phase 2 -- see archive/graphql-poc-proposal.md) ────
#
# One mutation per existing REST write endpoint, implementing the ORM logic
# directly rather than reusing api/routes/lore_{folders,documents}.py --
# unlike searchLore, none of this is algorithmically interesting enough to
# justify reuse, and every REST write endpoint takes a FastAPI-injected
# BackgroundTasks parameter Ariadne resolvers don't have an equivalent for.
#
# Deliberately matches REST's behavior exactly, including one gap: REST's
# delete_lore_folder cascades the DB delete (via the model's
# cascade="all, delete-orphan") but never cleans up embeddings/FTS entries
# for the documents that cascade away with it. Not fixed here -- this phase
# is parity with what exists, not a redesign/improvement pass, so
# deleteLoreFolder inherits the same gap rather than silently doing more
# than its REST equivalent.


@mutation.field("createLoreFolder")
def resolve_create_lore_folder(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> LoreFolder:
    db = _db(info)
    folder = LoreFolder(
        project_id=input["project_id"],
        parent_folder_id=input.get("parent_folder_id"),
        name=input["name"],
        position=input.get("position", 0),
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


@mutation.field("updateLoreFolder")
def resolve_update_lore_folder(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> LoreFolder:
    db = _db(info)
    folder = db.query(LoreFolder).filter(LoreFolder.id == id).first()
    if folder is None:
        raise _not_found("Lore folder", id)
    if "name" in input:
        folder.name = input["name"]
    # `in input`, not `is not None`: the client can explicitly set
    # parentFolderId to null to move a folder to root, which needs to be
    # distinguishable from "field not provided, don't touch it" -- verified
    # live that Ariadne/graphql-core surfaces that distinction correctly
    # (see the proposal doc's Phase 2 write-up).
    if "parent_folder_id" in input:
        folder.parent_folder_id = input["parent_folder_id"]
    if "position" in input:
        folder.position = input["position"]
    db.commit()
    db.refresh(folder)
    return folder


def _folder_document_ids(folder: LoreFolder) -> list[int]:
    ids = [document.id for document in folder.documents]
    for subfolder in folder.subfolders:
        ids.extend(_folder_document_ids(subfolder))
    return ids


@mutation.field("deleteLoreFolder")
def resolve_delete_lore_folder(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    folder = db.query(LoreFolder).filter(LoreFolder.id == id).first()
    if folder is None:
        raise _not_found("Lore folder", id)
    # The delete cascades to documents in this folder and its subfolders, so
    # collect their ids first to clear the search indexes afterwards.
    document_ids = _folder_document_ids(folder)
    db.delete(folder)
    db.commit()
    for document_id in document_ids:
        _fire_and_forget(delete_lore_document_embedding(document_id))
        delete_lore_document_fts(document_id)
    return True


@mutation.field("createLoreDocument")
def resolve_create_lore_document(
    _obj: object, info: GraphQLResolveInfo, input: dict[str, object]
) -> LoreDocument:
    db = _db(info)
    document = LoreDocument(
        project_id=input["project_id"],
        folder_id=input.get("folder_id"),
        title=input["title"],
        content=input.get("content"),
        position=input.get("position", 0),
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    if document.content:
        _fire_and_forget(embed_lore_document(document.id, document.content))
        index_lore_document_fts(
            document.id,
            document.title,
            document.content,
            document.project_id,
            document.folder_id,
        )
    return document


@mutation.field("updateLoreDocument")
def resolve_update_lore_document(
    _obj: object, info: GraphQLResolveInfo, id: int, input: dict[str, object]
) -> LoreDocument:
    db = _db(info)
    document = db.query(LoreDocument).filter(LoreDocument.id == id).first()
    if document is None:
        raise _not_found("Lore document", id)

    content_changed = False
    if "title" in input:
        document.title = input["title"]
    if "content" in input:
        document.content = input["content"]
        content_changed = True
    if "folder_id" in input:
        document.folder_id = input["folder_id"]
    if "position" in input:
        document.position = input["position"]

    db.commit()
    db.refresh(document)

    if content_changed and document.content and not document.is_archived:
        _fire_and_forget(embed_lore_document(document.id, document.content))
        index_lore_document_fts(
            document.id,
            document.title,
            document.content,
            document.project_id,
            document.folder_id,
        )
    return document


@mutation.field("archiveLoreDocument")
def resolve_archive_lore_document(_obj: object, info: GraphQLResolveInfo, id: int) -> LoreDocument:
    db = _db(info)
    document = db.query(LoreDocument).filter(LoreDocument.id == id).first()
    if document is None:
        raise _not_found("Lore document", id)
    document.is_archived = True
    db.commit()
    db.refresh(document)
    _fire_and_forget(delete_lore_document_embedding(document.id))
    delete_lore_document_fts(document.id)
    return document


@mutation.field("unarchiveLoreDocument")
def resolve_unarchive_lore_document(
    _obj: object, info: GraphQLResolveInfo, id: int
) -> LoreDocument:
    db = _db(info)
    document = db.query(LoreDocument).filter(LoreDocument.id == id).first()
    if document is None:
        raise _not_found("Lore document", id)
    document.is_archived = False
    db.commit()
    db.refresh(document)
    if document.content:
        _fire_and_forget(embed_lore_document(document.id, document.content))
        index_lore_document_fts(
            document.id,
            document.title,
            document.content,
            document.project_id,
            document.folder_id,
        )
    return document


@mutation.field("deleteLoreDocument")
def resolve_delete_lore_document(_obj: object, info: GraphQLResolveInfo, id: int) -> bool:
    db = _db(info)
    document = db.query(LoreDocument).filter(LoreDocument.id == id).first()
    if document is None:
        raise _not_found("Lore document", id)
    # Capture as a real int before deleting: GraphQL's ID! scalar delivers
    # `id` as a str (confirmed live -- ariadne/graphql-core coerce ID to
    # str regardless of the Python type hint here), and
    # delete_lore_document_fts's raw SQL DELETE against FTS5's UNINDEXED
    # document_id column doesn't coerce str-vs-int the way SQLAlchemy's
    # typed query layer does above -- silently matches zero rows instead
    # of erroring. Caught live: the FTS row survived a real delete call
    # with no exception anywhere. document.id (an ORM int attribute) is
    # captured now since `document` itself is unusable after db.delete().
    document_id = document.id
    db.delete(document)
    db.commit()
    _fire_and_forget(delete_lore_document_embedding(document_id))
    delete_lore_document_fts(document_id)
    return True
