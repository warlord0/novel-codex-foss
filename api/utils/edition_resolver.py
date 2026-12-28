"""Resolve a published Edition's chapters/acts for export.

See docs/architecture/edition-control-proposal.md. edition_chapters is a
frozen manifest (which chapters existed, in what order, under what title)
but deliberately carries no content column -- chapter body text is resolved
here, on demand, from chapter_history rather than duplicated at edition
creation time.
"""

from datetime import datetime

from models import (  # pyright: ignore[reportImplicitRelativeImport]
    Chapter,
    ChapterHistory,
    Edition,
    EditionAct,
    EditionChapter,
)
from sqlalchemy import func
from sqlalchemy.orm import Session
from utils.epub_generator import ResolvedAct, ResolvedChapter


def resolve_chapter_content(db: Session, chapter_id: int, as_of: datetime) -> str | None:
    """The chapter's content as it stood at the `as_of` instant (an
    edition's `created_at`).

    The earliest chapter_history row with `history_created_at >= as_of` is
    exactly the content that was live at `as_of` -- the store_chapter_history
    trigger (and the unconditional delete-time snapshot added in Bite 2)
    always snapshot a chapter's OLD content immediately before it's
    overwritten or the row is deleted, and history is append-only, so the
    first post-`as_of` snapshot necessarily captures whatever was
    continuously live from `as_of` until that edit/delete. If no such row
    exists, the chapter hasn't changed since `as_of`, so its current live
    content (or None, if it's since been deleted without ever having had
    content to lose -- see Bite 2) *is* the answer.

    Both sides of the comparison go through func.datetime() to normalize
    formatting before comparing. SQLite has no real DATETIME type -- these
    are TEXT columns -- and `history_created_at`'s own server_default
    (CURRENT_TIMESTAMP, evaluated by SQLite itself) produces
    'YYYY-MM-DD HH:MM:SS', while SQLAlchemy binds a Python `datetime`
    parameter as 'YYYY-MM-DD HH:MM:SS.ffffff' (always 6-digit microseconds,
    even when zero). Compared as plain strings, an equal-instant history row
    would lexicographically sort *before* the bound parameter (a string is
    always "less than" a longer string sharing its exact prefix), so `>=`
    would wrongly exclude same-second matches without this normalization --
    verified empirically before relying on it, not assumed.
    """
    earliest_since = (
        db.query(ChapterHistory)
        .filter(
            ChapterHistory.chapter_id == chapter_id,
            func.datetime(ChapterHistory.history_created_at) >= func.datetime(as_of),
        )
        .order_by(ChapterHistory.history_created_at.asc(), ChapterHistory.id.asc())
        .first()
    )
    if earliest_since is not None:
        return earliest_since.content

    chapter_obj = db.get(Chapter, chapter_id)
    return chapter_obj.content if chapter_obj is not None else None


def resolve_edition_chapters_and_acts(
    db: Session, edition: Edition
) -> tuple[list[ResolvedChapter], list[ResolvedAct]]:
    """Resolve an edition's frozen manifest into content ready for
    generate_epub_from_book -- structure from edition_chapters/edition_acts,
    chapter body text resolved on demand (acts need no resolution, they're
    pure structure already fully captured in edition_acts).
    """
    manifest_chapters = (
        db.query(EditionChapter)
        .filter(EditionChapter.edition_id == edition.id)
        .order_by(EditionChapter.sequence)
        .all()
    )
    resolved_chapters = [
        ResolvedChapter(
            sequence=ec.sequence,
            title=ec.title,
            content=resolve_chapter_content(db, ec.chapter_id, edition.created_at),
        )
        for ec in manifest_chapters
    ]

    manifest_acts = (
        db.query(EditionAct)
        .filter(EditionAct.edition_id == edition.id)
        .order_by(EditionAct.sequence)
        .all()
    )
    resolved_acts = [
        ResolvedAct(
            sequence=ea.sequence,
            title=ea.title,
            description=ea.description,
            starts_at_chapter=ea.starts_at_chapter,
        )
        for ea in manifest_acts
    ]

    return resolved_chapters, resolved_acts


def edition_display_label(edition: Edition) -> str:
    """The reader-visible label for an edition -- an author-supplied
    `label` (e.g. "Second Edition") if one was set at creation time,
    otherwise a plain numbered fallback. Passed to
    generate_epub_from_book's `edition_label` param so exports of a
    specific edition record which one they are, distinct from a live/draft
    export (which passes no label at all).
    """
    return edition.label or f"Edition {edition.edition_number}"
