"""Tests for the temporal timeline solver.

Covers services/temporal_calculator.py against the relation shapes the War
Torn pilot validated — ABSOLUTE anchor, AFTER_CHAPTER chains, AFTER_EVENT,
CONCURRENT same-scene overlap, FLASHBACK negative offsets, circular
dependencies surfacing as findings. The computed-view surface (chronological
timeline, conflicts, unplaced chapters, book spans, recalculate) is
GraphQL-only now (Phase 13) -- see test_graphql_timeline_views.py.
"""

import pytest
from models import (
    Chapter,
    ChapterTemporalMarker,
    ConfidenceLevel,
    DurationUnit,
    PrecisionType,
    RelationType,
    TimelineEvent,
)
from services.temporal_calculator import (
    CircularDependencyError,
    calculate_start_day,
    convert_to_days,
    recalculate_chapter,
    recalculate_project_timeline,
    validate_temporal_marker,
)


@pytest.fixture
def chapters(db_session, sample_book):
    """Five sequential chapters in the sample book."""
    result = []
    for seq in range(1, 6):
        chapter = Chapter(
            book_id=sample_book.id,
            sequence=seq,
            title=f"Chapter {seq}",
            content=f"Content of chapter {seq}",
            word_count=4,
        )
        db_session.add(chapter)
        result.append(chapter)
    db_session.commit()
    for chapter in result:
        db_session.refresh(chapter)
    return result


def _marker(chapter, book, **kwargs) -> ChapterTemporalMarker:
    defaults = {
        "chapter_id": chapter.id,
        "book_id": book.id,
        "project_id": book.project_id,
        "series_id": book.series_id,
        "relation_type": RelationType.ABSOLUTE,
    }
    defaults.update(kwargs)
    return ChapterTemporalMarker(**defaults)


# ── convert_to_days ────────────────────────────────────────────────────────────


def test_convert_to_days_units():
    assert convert_to_days(3, DurationUnit.DAYS) == 3
    assert convert_to_days(2, DurationUnit.WEEKS) == 14
    assert convert_to_days(1, DurationUnit.MONTHS) == 30
    assert convert_to_days(1, DurationUnit.YEARS) == 365
    assert convert_to_days(12, DurationUnit.HOURS) == 0  # sub-day floors to 0
    assert convert_to_days(None, DurationUnit.DAYS) == 0
    assert convert_to_days(3, None) == 0


# ── solver ─────────────────────────────────────────────────────────────────────


def test_absolute_anchor(db_session, sample_book, chapters):
    """ABSOLUTE markers pin a chapter to a fixed day (duration_value)."""
    marker = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=0,
        duration_unit=DurationUnit.DAYS,
        chapter_duration_value=1,
        chapter_duration_unit=DurationUnit.DAYS,
    )
    db_session.add(marker)
    db_session.commit()

    recalculate_chapter(db_session, chapters[0].id)
    db_session.commit()

    assert marker.calculated_start_day == 0
    assert marker.calculated_end_day == 1
    assert marker.calculation_error is None


def test_after_chapter_chain(db_session, sample_book, chapters):
    """The War Torn ch.1 → ch.4 shape: 'the third day after the ridge action'."""
    anchor = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=0,
        duration_unit=DurationUnit.DAYS,
        chapter_duration_value=1,
        chapter_duration_unit=DurationUnit.DAYS,
    )
    follower = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=chapters[0].id,
        duration_value=3,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add_all([anchor, follower])
    db_session.commit()

    recalculate_chapter(db_session, chapters[1].id)
    db_session.commit()

    # follower starts 3 days after the anchor's END (day 1)
    assert follower.calculated_start_day == 4
    assert follower.calculated_end_day == 4  # no own duration ⇒ 0-day span


def test_after_previous(db_session, sample_book, chapters):
    """AFTER_PREVIOUS follows the previous chapter in sequence."""
    first = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=10,
        duration_unit=DurationUnit.DAYS,
        chapter_duration_value=2,
        chapter_duration_unit=DurationUnit.DAYS,
    )
    second = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.AFTER_PREVIOUS,
        duration_value=2,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add_all([first, second])
    db_session.commit()

    recalculate_chapter(db_session, chapters[1].id)
    db_session.commit()

    # Chapter 5 ends day 12, chapter 6 starts 2 days later
    assert second.calculated_start_day == 14


def test_after_event(db_session, sample_book, sample_project, chapters):
    """Chapters can anchor against named events ('1 week before The Battle')."""
    event = TimelineEvent(
        project_id=sample_project.id,
        name="The Ridge Action",
        calculated_day=0,
        is_anchor=True,
    )
    db_session.add(event)
    db_session.commit()

    marker = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.AFTER_EVENT,
        relation_target_event_id=event.id,
        duration_value=1,
        duration_unit=DurationUnit.WEEKS,
    )
    db_session.add(marker)
    db_session.commit()

    recalculate_chapter(db_session, chapters[0].id)
    db_session.commit()

    assert marker.calculated_start_day == 7


def test_concurrent_alignment(db_session, sample_book, chapters):
    """The War Torn ch.23/ch.29 shape: same scene, two POVs, one day."""
    anchor = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=285,
        duration_unit=DurationUnit.DAYS,
        chapter_duration_value=1,
        chapter_duration_unit=DurationUnit.DAYS,
    )
    concurrent = _marker(
        chapters[4],
        sample_book,
        relation_type=RelationType.CONCURRENT,
        relation_target_chapter_id=chapters[0].id,
    )
    db_session.add_all([anchor, concurrent])
    db_session.commit()

    recalculate_chapter(db_session, chapters[4].id)
    db_session.commit()

    assert concurrent.calculated_start_day == 285  # aligns to target START


def test_flashback_negative_offset(db_session, sample_book, chapters):
    """FLASHBACK subtracts its offset — positions can go negative."""
    anchor = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=0,
        duration_unit=DurationUnit.DAYS,
    )
    flashback = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.FLASHBACK,
        relation_target_chapter_id=chapters[0].id,
        duration_value=17,
        duration_unit=DurationUnit.YEARS,
    )
    db_session.add_all([anchor, flashback])
    db_session.commit()

    recalculate_chapter(db_session, chapters[1].id)
    db_session.commit()

    assert flashback.calculated_start_day == -6205  # 17 * 365 before day 0


def test_circular_dependency_detected(db_session, sample_book, chapters):
    """Two chapters anchored on each other is a finding, not a crash."""
    m1 = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=chapters[1].id,
        duration_value=1,
        duration_unit=DurationUnit.DAYS,
    )
    m2 = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=chapters[0].id,
        duration_value=1,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add_all([m1, m2])
    db_session.commit()

    with pytest.raises(CircularDependencyError):
        calculate_start_day(db_session, m1)
    assert m1.calculation_error is not None
    assert "Circular" in m1.calculation_error


def test_project_recalculation_accumulates_errors(db_session, sample_book, chapters):
    """Project-wide recalc reports failures per chapter and keeps going."""
    good = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=5,
        duration_unit=DurationUnit.DAYS,
    )
    broken = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=chapters[2].id,  # target has no marker
        duration_value=1,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add_all([good, broken])
    db_session.commit()

    result = recalculate_project_timeline(db_session, sample_book.project_id)
    db_session.commit()

    assert result.success_count == 1
    assert result.error_count == 1
    assert good.calculated_start_day == 5
    assert broken.calculation_error is not None


def test_project_recalculation_visits_each_marker_once(db_session, monkeypatch, sample_book):
    """A single AFTER_PREVIOUS chain must be recalculated once per marker, not once
    per marker per ancestor — the latter is O(n^2) and was the cause of
    recalculate_timeline timing out on larger projects."""
    import services.temporal_calculator as tc

    chain_length = 12
    chain_chapters = []
    for seq in range(1, chain_length + 1):
        chapter = Chapter(
            book_id=sample_book.id, sequence=seq, title=f"Chain {seq}", content="x", word_count=1
        )
        db_session.add(chapter)
        chain_chapters.append(chapter)
    db_session.commit()
    for chapter in chain_chapters:
        db_session.refresh(chapter)

    markers = [
        _marker(
            chain_chapters[0],
            sample_book,
            relation_type=RelationType.ABSOLUTE,
            duration_value=0,
            duration_unit=DurationUnit.DAYS,
        )
    ]
    for chapter in chain_chapters[1:]:
        markers.append(
            _marker(
                chapter,
                sample_book,
                relation_type=RelationType.AFTER_PREVIOUS,
                duration_value=1,
                duration_unit=DurationUnit.DAYS,
            )
        )
    db_session.add_all(markers)
    db_session.commit()

    call_count = 0
    real_calculate_start_day = tc.calculate_start_day

    def counting_calculate_start_day(db, marker, visited=None):
        nonlocal call_count
        call_count += 1
        return real_calculate_start_day(db, marker, visited)

    monkeypatch.setattr(tc, "calculate_start_day", counting_calculate_start_day)

    result = tc.recalculate_project_timeline(db_session, sample_book.project_id)

    assert result.error_count == 0
    assert result.success_count == chain_length
    # Before the shared-`seen` fix this was chain_length*(chain_length+1)/2 (78 for n=12)
    assert call_count == chain_length


def test_validate_requires_targets(db_session, sample_book, chapters):
    marker = _marker(chapters[0], sample_book, relation_type=RelationType.AFTER_CHAPTER)
    errors = validate_temporal_marker(db_session, marker)
    assert any("relation_target_chapter_id" in e for e in errors)

    marker2 = _marker(chapters[0], sample_book, relation_type=RelationType.CONCURRENT)
    errors2 = validate_temporal_marker(db_session, marker2)
    assert any("CONCURRENT requires" in e for e in errors2)


def test_validate_duration_consistency(db_session, sample_book, chapters):
    marker = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=3,
        duration_unit=None,
    )
    errors = validate_temporal_marker(db_session, marker)
    assert any("both be set" in e for e in errors)
