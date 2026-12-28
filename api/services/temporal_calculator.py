"""Temporal calculation engine for chapter timelines.

Derives absolute day positions for chapters from their relation graph:
relations first, absolutes derived. Contradictions and unresolvable
references are stored on the marker (calculation_error) rather than
raised to the caller — they surface as continuity findings, which is
the product.

Ported from the feature/temporal-timeline-system branch; the core
recursion and cycle detection survive, modernised for SQLAlchemy 2.0
typing and split into per-relation helpers.
"""

from models import (  # pyright: ignore[reportImplicitRelativeImport]
    Book,
    Chapter,
    ChapterTemporalMarker,
    DurationUnit,
    RelationType,
    TimelineEvent,
)
from sqlalchemy import and_
from sqlalchemy.orm import Session


class TemporalCalculationError(Exception):
    """Raised when temporal calculation encounters an error."""


class CircularDependencyError(TemporalCalculationError):
    """Raised when circular dependencies are detected in temporal relations."""


_DAYS_PER_UNIT: dict[DurationUnit, float] = {
    DurationUnit.MINUTES: 1 / (60 * 24),
    DurationUnit.HOURS: 1 / 24,
    DurationUnit.DAYS: 1,
    DurationUnit.WEEKS: 7,
    DurationUnit.MONTHS: 30,  # approximate by design
    DurationUnit.YEARS: 365,  # approximate by design
}


def convert_to_days(value: int | None, unit: DurationUnit | None) -> int:
    """Convert a duration value+unit to whole days (sub-day spans floor to 0)."""
    if value is None or unit is None:
        return 0
    return int(value * _DAYS_PER_UNIT.get(unit, 0))


def get_previous_chapter(db: Session, chapter_id: int) -> Chapter | None:
    """Get the previous chapter by sequence within the same book."""
    chapter = db.get(Chapter, chapter_id)
    if chapter is None:
        return None
    return (
        db.query(Chapter)
        .filter(and_(Chapter.book_id == chapter.book_id, Chapter.sequence < chapter.sequence))
        .order_by(Chapter.sequence.desc())
        .first()
    )


def get_temporal_marker(db: Session, chapter_id: int) -> ChapterTemporalMarker | None:
    """Get the temporal marker for a chapter, if any."""
    return (
        db.query(ChapterTemporalMarker)
        .filter(ChapterTemporalMarker.chapter_id == chapter_id)
        .first()
    )


def find_dependent_markers(db: Session, chapter_id: int) -> list[ChapterTemporalMarker]:
    """Find all markers whose position depends on the given chapter."""
    dependents = (
        db.query(ChapterTemporalMarker)
        .filter(ChapterTemporalMarker.relation_target_chapter_id == chapter_id)
        .all()
    )

    # AFTER_PREVIOUS markers whose previous-in-sequence is this chapter
    chapter = db.get(Chapter, chapter_id)
    if chapter is not None:
        next_chapters = (
            db.query(Chapter)
            .filter(
                and_(
                    Chapter.book_id == chapter.book_id,
                    Chapter.sequence > chapter.sequence,
                )
            )
            .all()
        )
        for next_chapter in next_chapters:
            marker = get_temporal_marker(db, next_chapter.id)
            if marker is not None and marker.relation_type == RelationType.AFTER_PREVIOUS:
                prev = get_previous_chapter(db, next_chapter.id)
                if prev is not None and prev.id == chapter_id:
                    dependents.append(marker)

    return dependents


def _resolve_target_marker_end(db: Session, target_chapter_id: int, visited: set[int]) -> int:
    """Resolve (calculating if necessary) the end day of a target chapter's marker."""
    target_marker = get_temporal_marker(db, target_chapter_id)
    if target_marker is None:
        raise TemporalCalculationError(f"Target chapter {target_chapter_id} has no temporal marker")
    if target_marker.calculated_end_day is None:
        target_start = calculate_start_day(db, target_marker, visited.copy())
        target_marker.calculated_start_day = target_start
        target_marker.calculated_end_day = calculate_end_day(target_start, target_marker)
        db.flush()
    return target_marker.calculated_end_day if target_marker.calculated_end_day is not None else 0


def _resolve_target_marker_start(db: Session, target_chapter_id: int, visited: set[int]) -> int:
    """Resolve (calculating if necessary) the start day of a target chapter's marker."""
    target_marker = get_temporal_marker(db, target_chapter_id)
    if target_marker is None:
        raise TemporalCalculationError(f"Target chapter {target_chapter_id} has no temporal marker")
    if target_marker.calculated_start_day is None:
        target_start = calculate_start_day(db, target_marker, visited.copy())
        target_marker.calculated_start_day = target_start
        target_marker.calculated_end_day = calculate_end_day(target_start, target_marker)
        db.flush()
        return target_start
    return target_marker.calculated_start_day


def _resolve_event_day(db: Session, event_id: int) -> int:
    """Resolve a timeline event's calculated day, or raise if unplaced."""
    event = db.get(TimelineEvent, event_id)
    if event is None:
        raise TemporalCalculationError(f"Target event {event_id} not found")
    if event.calculated_day is None:
        raise TemporalCalculationError(f"Target event '{event.name}' has no calculated_day")
    return event.calculated_day


def _validate_cross_book_reference(db: Session, marker: ChapterTemporalMarker) -> None:
    """A cross-book chapter reference must stay within the project (and series, if any)."""
    if marker.relation_target_chapter_id is None:
        return
    target_chapter = db.get(Chapter, marker.relation_target_chapter_id)
    current_chapter = db.get(Chapter, marker.chapter_id)
    if target_chapter is None or current_chapter is None:
        raise TemporalCalculationError("Referenced chapter not found")

    target_book = db.get(Book, target_chapter.book_id)
    current_book = db.get(Book, current_chapter.book_id)
    if target_book is None or current_book is None:
        raise TemporalCalculationError("Referenced book not found")

    if target_book.project_id != current_book.project_id:
        raise TemporalCalculationError("Cannot reference chapter from different project")
    if current_book.series_id and target_book.series_id != current_book.series_id:
        raise TemporalCalculationError("Cannot reference chapter from different series")


def _start_after_previous(db: Session, marker: ChapterTemporalMarker, visited: set[int]) -> int:
    prev_chapter = get_previous_chapter(db, marker.chapter_id)
    if prev_chapter is None:
        return 0  # first chapter in the book
    prev_marker = get_temporal_marker(db, prev_chapter.id)
    if prev_marker is None:
        return 0  # previous chapter unplaced; treat as day 0
    prev_end = _resolve_target_marker_end(db, prev_chapter.id, visited)
    return prev_end + convert_to_days(marker.duration_value, marker.duration_unit)


def _start_after_chapter(db: Session, marker: ChapterTemporalMarker, visited: set[int]) -> int:
    if marker.relation_target_chapter_id is None:
        raise TemporalCalculationError("AFTER_CHAPTER requires relation_target_chapter_id")
    _validate_cross_book_reference(db, marker)
    target_end = _resolve_target_marker_end(db, marker.relation_target_chapter_id, visited)
    return target_end + convert_to_days(marker.duration_value, marker.duration_unit)


def _start_after_event(db: Session, marker: ChapterTemporalMarker) -> int:
    if marker.relation_target_event_id is None:
        raise TemporalCalculationError("AFTER_EVENT requires relation_target_event_id")
    event_day = _resolve_event_day(db, marker.relation_target_event_id)
    return event_day + convert_to_days(marker.duration_value, marker.duration_unit)


def _start_concurrent(db: Session, marker: ChapterTemporalMarker, visited: set[int]) -> int:
    if marker.relation_target_chapter_id is not None:
        return _resolve_target_marker_start(db, marker.relation_target_chapter_id, visited)
    if marker.relation_target_event_id is not None:
        return _resolve_event_day(db, marker.relation_target_event_id)
    raise TemporalCalculationError(
        "CONCURRENT requires either relation_target_chapter_id or relation_target_event_id"
    )


def _start_flashback(db: Session, marker: ChapterTemporalMarker, visited: set[int]) -> int:
    offset = convert_to_days(marker.duration_value, marker.duration_unit)
    if marker.relation_target_chapter_id is not None:
        target_start = _resolve_target_marker_start(db, marker.relation_target_chapter_id, visited)
        return target_start - offset
    if marker.relation_target_event_id is not None:
        return _resolve_event_day(db, marker.relation_target_event_id) - offset
    raise TemporalCalculationError("FLASHBACK requires a target chapter or event")


def calculate_start_day(
    db: Session, marker: ChapterTemporalMarker, visited: set[int] | None = None
) -> int:
    """Calculate the absolute start day for a marker, following its relation.

    Raises CircularDependencyError if the relation graph loops, or
    TemporalCalculationError for broken/incomplete references. Either way
    the error text is also stored on the marker for the UI's unplaced tray.
    """
    if visited is None:
        visited = set()
    if marker.chapter_id in visited:
        raise CircularDependencyError(
            f"Circular dependency detected involving chapter {marker.chapter_id}"
        )
    visited.add(marker.chapter_id)

    try:
        if marker.relation_type == RelationType.ABSOLUTE:
            # duration_value carries the absolute day number for ABSOLUTE markers
            return marker.duration_value or 0
        if marker.relation_type == RelationType.AFTER_PREVIOUS:
            return _start_after_previous(db, marker, visited)
        if marker.relation_type == RelationType.AFTER_CHAPTER:
            return _start_after_chapter(db, marker, visited)
        if marker.relation_type == RelationType.AFTER_EVENT:
            return _start_after_event(db, marker)
        if marker.relation_type == RelationType.CONCURRENT:
            return _start_concurrent(db, marker, visited)
        if marker.relation_type == RelationType.FLASHBACK:
            return _start_flashback(db, marker, visited)
        raise TemporalCalculationError(f"Unknown relation_type: {marker.relation_type}")
    except TemporalCalculationError as e:
        marker.calculation_error = str(e)
        db.flush()
        raise


def calculate_end_day(start_day: int, marker: ChapterTemporalMarker) -> int:
    """End day is always start + this chapter's own span (0 if unset)."""
    if marker.chapter_duration_value is not None and marker.chapter_duration_unit is not None:
        span = convert_to_days(marker.chapter_duration_value, marker.chapter_duration_unit)
        return start_day + max(span, 0)
    return start_day


def recalculate_chapter(db: Session, chapter_id: int, _seen: set[int] | None = None) -> None:
    """Recalculate one chapter's position and cascade to its dependents."""
    if _seen is None:
        _seen = set()
    if chapter_id in _seen:
        return  # dependency graph loop between dependents; each marker keeps its error
    _seen.add(chapter_id)

    marker = get_temporal_marker(db, chapter_id)
    if marker is None:
        return

    try:
        start_day = calculate_start_day(db, marker)
        marker.calculated_start_day = start_day
        marker.calculated_end_day = calculate_end_day(start_day, marker)
        marker.calculation_error = None
    except TemporalCalculationError as e:
        marker.calculation_error = str(e)
        raise
    finally:
        for dependent in find_dependent_markers(db, chapter_id):
            if dependent.chapter_id not in _seen:
                try:
                    recalculate_chapter(db, dependent.chapter_id, _seen)
                except TemporalCalculationError:
                    pass  # dependent keeps its own calculation_error


class RecalculationResult:
    """Outcome of a project-wide recalculation."""

    def __init__(self) -> None:
        self.success_count: int = 0
        self.error_count: int = 0
        self.errors: list[dict[str, int | str]] = []


def recalculate_project_timeline(db: Session, project_id: int) -> RecalculationResult:
    """Recalculate every marker in a project. Errors accumulate, never raise."""
    markers = (
        db.query(ChapterTemporalMarker).filter(ChapterTemporalMarker.project_id == project_id).all()
    )

    # Clear solver output so stale positions can't satisfy dependencies
    for marker in markers:
        marker.calculated_start_day = None
        marker.calculated_end_day = None
        marker.calculation_error = None
    db.flush()

    # `seen` is shared across every top-level call in this loop (not just within
    # one marker's own cascade) so a marker already resolved as someone else's
    # dependent is never walked again. Without this, a long AFTER_PREVIOUS chain
    # of N chapters got re-cascaded from every node in it — O(n^2) recalculations
    # instead of O(n) — which is what made this time out on larger projects.
    seen: set[int] = set()
    for marker in markers:
        if marker.chapter_id in seen:
            continue
        try:
            recalculate_chapter(db, marker.chapter_id, seen)
        except TemporalCalculationError:
            pass  # error already stored on the marker; tallied below

    result = RecalculationResult()
    for marker in markers:
        if marker.calculation_error:
            result.error_count += 1
            result.errors.append(
                {"chapter_id": marker.chapter_id, "error": marker.calculation_error}
            )
        else:
            result.success_count += 1
    return result


def validate_temporal_marker(db: Session, marker: ChapterTemporalMarker) -> list[str]:
    """Validate a marker without persisting solver output. Returns error messages."""
    errors: list[str] = []

    if marker.relation_type == RelationType.AFTER_CHAPTER:
        if marker.relation_target_chapter_id is None:
            errors.append("AFTER_CHAPTER requires relation_target_chapter_id")
        elif db.get(Chapter, marker.relation_target_chapter_id) is None:
            errors.append(f"Target chapter {marker.relation_target_chapter_id} not found")

    if marker.relation_type == RelationType.AFTER_EVENT:
        if marker.relation_target_event_id is None:
            errors.append("AFTER_EVENT requires relation_target_event_id")
        elif db.get(TimelineEvent, marker.relation_target_event_id) is None:
            errors.append(f"Target event {marker.relation_target_event_id} not found")

    if marker.relation_type in (RelationType.CONCURRENT, RelationType.FLASHBACK) and (
        marker.relation_target_chapter_id is None and marker.relation_target_event_id is None
    ):
        errors.append(
            f"{marker.relation_type.name} requires either "
            "relation_target_chapter_id or relation_target_event_id"
        )

    if (marker.duration_value is None) != (marker.duration_unit is None):
        errors.append("duration_value and duration_unit must both be set or both be null")

    if errors:
        return errors  # structural errors make calculation pointless

    try:
        _ = calculate_start_day(db, marker)
    except CircularDependencyError as e:
        errors.append(str(e))
    except TemporalCalculationError as e:
        errors.append(f"Calculation error: {str(e)}")

    return errors
