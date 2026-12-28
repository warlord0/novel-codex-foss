"""Tests for the edition content-resolution rule (docs/architecture/
edition-control-proposal.md, Bite 5) -- the highest-risk correctness piece
of the whole feature: reconstructing a past edition's exact chapter content
without ever duplicating it, purely from chapter_history.

Timestamps are set explicitly throughout rather than relying on real
wall-clock delays between statements -- both Edition.created_at and
ChapterHistory.history_created_at use SQLite's CURRENT_TIMESTAMP (whole-
second precision, see models.py's comment on Edition.created_at), so tests
that raced the clock would be flaky by construction. Explicit timestamps
let every test assert the exact boundary condition (before/at/after) it
means to.
"""

from datetime import datetime, timedelta

from models import Act, Chapter, ChapterHistory, Edition, EditionAct, EditionChapter
from utils.edition_resolver import resolve_chapter_content, resolve_edition_chapters_and_acts

T0 = datetime(2026, 1, 1, 12, 0, 0)


def test_resolve_content_falls_back_to_live_when_never_edited_since(db_session, sample_book):
    """No chapter_history row at or after the edition -- current live
    content is the edition's content by definition."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content="Original content.")
    db_session.add(chapter)
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter.id, as_of=T0)
    assert resolved == "Original content."


def test_resolve_content_uses_earliest_snapshot_at_or_after_edition(db_session, sample_book):
    """A chapter edited after the edition was created -- the resolver must
    return what was live AT the edition, not the current (post-edit)
    content."""
    chapter = Chapter(
        book_id=sample_book.id, sequence=1, title="Ch1", content="Content after edit."
    )
    db_session.add(chapter)
    db_session.commit()

    # Simulates the trigger's snapshot of the pre-edit content, taken after
    # the edition was created.
    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=1,
            title="Ch1",
            content="Content at edition time.",
            word_count=4,
            history_created_at=T0 + timedelta(seconds=5),
        )
    )
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter.id, as_of=T0)
    assert resolved == "Content at edition time."


def test_resolve_content_ignores_snapshots_before_the_edition(db_session, sample_book):
    """A history row from *before* the edition was created is a stale edit
    from a prior era, not this edition's content -- must not be picked up."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content="Live content.")
    db_session.add(chapter)
    db_session.commit()

    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=1,
            title="Ch1",
            content="Ancient pre-edition content.",
            word_count=3,
            history_created_at=T0 - timedelta(days=1),
        )
    )
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter.id, as_of=T0)
    assert resolved == "Live content."


def test_resolve_content_picks_earliest_of_several_post_edition_snapshots(db_session, sample_book):
    """Multiple edits after the edition -- must use the FIRST one after the
    edition (the content that was live at the edition's moment), not the
    latest."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content="Third draft.")
    db_session.add(chapter)
    db_session.commit()

    db_session.add_all(
        [
            ChapterHistory(
                chapter_id=chapter.id,
                sequence=1,
                title="Ch1",
                content="At edition time.",
                word_count=3,
                history_created_at=T0 + timedelta(seconds=1),
            ),
            ChapterHistory(
                chapter_id=chapter.id,
                sequence=1,
                title="Ch1",
                content="Second draft.",
                word_count=2,
                history_created_at=T0 + timedelta(seconds=10),
            ),
        ]
    )
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter.id, as_of=T0)
    assert resolved == "At edition time."


def test_resolve_content_at_exact_boundary_counts_as_since(db_session, sample_book):
    """A snapshot timestamped exactly equal to the edition's created_at
    counts as 'since' (>=), matching the whole-second-truncation reasoning
    in models.py's comment on Edition.created_at."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content="Post-edit.")
    db_session.add(chapter)
    db_session.commit()

    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=1,
            title="Ch1",
            content="At the boundary.",
            word_count=3,
            history_created_at=T0,
        )
    )
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter.id, as_of=T0)
    assert resolved == "At the boundary."


def test_resolve_content_deleted_chapter_with_post_edition_history(db_session, sample_book):
    """A chapter deleted after the edition (with Bite 2's unconditional
    delete-time snapshot already having fired) -- content still resolves
    via chapter_history even though the live chapter row is gone."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content="Final content.")
    db_session.add(chapter)
    db_session.commit()
    chapter_id = chapter.id

    # Simulates Bite 2's pre-delete snapshot.
    db_session.add(
        ChapterHistory(
            chapter_id=chapter_id,
            sequence=1,
            title="Ch1",
            content="Final content.",
            word_count=2,
            history_created_at=T0 + timedelta(seconds=1),
        )
    )
    db_session.delete(chapter)
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter_id, as_of=T0)
    assert resolved == "Final content."


def test_resolve_content_deleted_chapter_never_edited_since_edition(db_session, sample_book):
    """A chapter with no content at all (never written), deleted without
    ever having anything worth snapshotting (Bite 2 skips the guard for
    None content) -- resolves to None, not an error."""
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", content=None)
    db_session.add(chapter)
    db_session.commit()
    chapter_id = chapter.id

    db_session.delete(chapter)
    db_session.commit()

    resolved = resolve_chapter_content(db_session, chapter_id, as_of=T0)
    assert resolved is None


def test_resolve_edition_chapters_and_acts_full_manifest(db_session, sample_book):
    """End-to-end: a two-chapter, one-act edition where one chapter has
    since been edited and one hasn't -- resolves the correct mixed content
    and preserves manifest ordering/structure."""
    act = Act(book_id=sample_book.id, title="Act One", sequence=1, starts_at_chapter=1)
    ch1 = Chapter(book_id=sample_book.id, sequence=1, title="Chapter One", content="Edited since.")
    ch2 = Chapter(
        book_id=sample_book.id, sequence=2, title="Chapter Two", content="Unchanged content."
    )
    db_session.add_all([act, ch1, ch2])
    db_session.commit()

    edition = Edition(book_id=sample_book.id, edition_number=1, created_at=T0)
    db_session.add(edition)
    db_session.commit()

    db_session.add_all(
        [
            EditionChapter(
                edition_id=edition.id, chapter_id=ch1.id, sequence=1, title="Chapter One"
            ),
            EditionChapter(
                edition_id=edition.id, chapter_id=ch2.id, sequence=2, title="Chapter Two"
            ),
            EditionAct(
                edition_id=edition.id,
                sequence=1,
                title="Act One",
                description=None,
                starts_at_chapter=1,
            ),
        ]
    )
    db_session.add(
        ChapterHistory(
            chapter_id=ch1.id,
            sequence=1,
            title="Chapter One",
            content="At edition time.",
            word_count=3,
            history_created_at=T0 + timedelta(seconds=1),
        )
    )
    db_session.commit()

    resolved_chapters, resolved_acts = resolve_edition_chapters_and_acts(db_session, edition)

    assert [c.content for c in resolved_chapters] == ["At edition time.", "Unchanged content."]
    assert [c.title for c in resolved_chapters] == ["Chapter One", "Chapter Two"]
    assert len(resolved_acts) == 1
    assert resolved_acts[0].title == "Act One"
    assert resolved_acts[0].starts_at_chapter == 1
