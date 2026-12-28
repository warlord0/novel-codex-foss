"""Tests for the timeline computed-view GraphQL queries and the
recalculateTimeline mutation (Phase 13 -- see
archive/graphql-poc-proposal.md "Phase 13: Timeline computed
views").

Revisits Phase 12's "staying REST" call on these five endpoints
(chronological, book-spans, conflicts, unplaced, recalculate) once
TimelinePage.svelte's 7-call Promise.all made the round-trip-collapsing
case concrete. Resolvers are a direct port of the now-deleted
routes/timeline.py's own helper functions, not a rewrite -- these tests
mirror what test_temporal.py's now-removed "REST surface" section
covered, rewritten against GraphQL instead of the retired REST routes.
"""

from models import Book, Chapter, ChapterTemporalMarker, DurationUnit, RelationType
from services.temporal_calculator import recalculate_chapter


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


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


def _five_chapters(db_session, sample_book):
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


def test_chronological_timeline_and_conflicts(client, db_session, sample_project, sample_book):
    # Place three of five chapters; leave two unplaced. Markers constructed
    # directly (ChapterTemporalMarker CRUD is GraphQL-only, see
    # test_graphql_temporal_markers.py) -- recalculate_chapter is called
    # explicitly per marker, in creation order, mirroring what REST's old
    # create endpoint used to trigger automatically via
    # _recalculate_and_refresh.
    chapters = _five_chapters(db_session, sample_book)

    anchor = _marker(
        chapters[0],
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=0,
        duration_unit=DurationUnit.DAYS,
        chapter_duration_value=1,
        chapter_duration_unit=DurationUnit.DAYS,
    )
    db_session.add(anchor)
    db_session.commit()
    recalculate_chapter(db_session, chapters[0].id)
    db_session.commit()

    follower = _marker(
        chapters[1],
        sample_book,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=chapters[0].id,
        duration_value=3,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add(follower)
    db_session.commit()
    recalculate_chapter(db_session, chapters[1].id)
    db_session.commit()

    concurrent = _marker(
        chapters[4],
        sample_book,
        relation_type=RelationType.CONCURRENT,
        relation_target_chapter_id=chapters[0].id,
    )
    db_session.add(concurrent)
    db_session.commit()
    recalculate_chapter(db_session, chapters[4].id)
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!) {
          chronologicalTimeline(projectId: $projectId) { day chapters { chapterId } }
          timelineConflicts(projectId: $projectId) { valid warnings { type } }
          unplacedChapters(projectId: $projectId) { chapterId }
          bookTemporalSpans(projectId: $projectId) {
            bookId startDay endDay placedChapterCount totalChapterCount
          }
        }
        """,
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    data = result["data"]

    timeline = data["chronologicalTimeline"]
    assert timeline[0]["day"] == 0
    # anchor and its concurrent chapter share day 0
    assert {int(c["chapterId"]) for c in timeline[0]["chapters"]} == {
        chapters[0].id,
        chapters[4].id,
    }

    conflicts = data["timelineConflicts"]
    assert conflicts["valid"] is True
    unmarked = [w for w in conflicts["warnings"] if w["type"] == "no_temporal_marker"]
    assert len(unmarked) == 2  # chapters 3 and 4 have no markers

    unplaced_ids = {int(u["chapterId"]) for u in data["unplacedChapters"]}
    assert unplaced_ids == {chapters[2].id, chapters[3].id}

    span = data["bookTemporalSpans"][0]
    assert int(span["bookId"]) == sample_book.id
    assert span["startDay"] == 0
    assert span["endDay"] == 4
    assert span["placedChapterCount"] == 3
    assert span["totalChapterCount"] == 5


def test_unplaced_chapters_respects_book_scope(client, db_session, sample_project, sample_book):
    """unplacedChapters with no bookId/seriesId filter previously ignored scoping entirely."""
    chapters = _five_chapters(db_session, sample_book)
    other_book = Book(title="Other Book", project_id=sample_project.id, word_count=0)
    db_session.add(other_book)
    db_session.commit()
    db_session.refresh(other_book)
    other_chapter = Chapter(
        book_id=other_book.id, sequence=1, title="Other Chapter", content="x", word_count=1
    )
    db_session.add(other_chapter)
    db_session.commit()
    db_session.refresh(other_chapter)

    # All five sample_book chapters plus other_chapter are unplaced (no markers)
    unscoped = _graphql(
        client,
        "query($projectId: ID!) { unplacedChapters(projectId: $projectId) { chapterId } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in unscoped
    unscoped_ids = {int(u["chapterId"]) for u in unscoped["data"]["unplacedChapters"]}
    assert other_chapter.id in unscoped_ids
    assert all(c.id in unscoped_ids for c in chapters)

    scoped = _graphql(
        client,
        """
        query($projectId: ID!, $bookId: ID!) {
          unplacedChapters(projectId: $projectId, bookId: $bookId) { chapterId }
        }
        """,
        {"projectId": sample_project.id, "bookId": sample_book.id},
    )
    assert "errors" not in scoped
    scoped_ids = {int(u["chapterId"]) for u in scoped["data"]["unplacedChapters"]}
    assert other_chapter.id not in scoped_ids
    assert scoped_ids == {c.id for c in chapters}


def test_recalculate_timeline_mutation(
    client, db_session, sample_project, sample_book, sample_chapter
):
    marker = _marker(
        sample_chapter,
        sample_book,
        relation_type=RelationType.ABSOLUTE,
        duration_value=7,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add(marker)
    db_session.commit()

    result = _graphql(
        client,
        """
        mutation($projectId: ID!) {
          recalculateTimeline(projectId: $projectId) { successCount errorCount }
        }
        """,
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    data = result["data"]["recalculateTimeline"]
    assert data["successCount"] == 1
    assert data["errorCount"] == 0
