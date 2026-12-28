"""Tests for the ChapterTemporalMarker GraphQL queries and mutations
(Phase 12 -- see archive/graphql-poc-proposal.md's temporal
markers bite).

Covers the chapter-scoped query that fixes the real over-fetch bug
(ChapterEditor.svelte used to fetch every marker in a project just to
find one), the project-scoped list TimelinePage.svelte genuinely needs,
and the create/update/delete mutations -- including validation errors
and the recalculate-on-write side effect reused directly from
services/temporal_calculator.py.
"""

from models import Chapter, ChapterTemporalMarker, DurationUnit, RelationType


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def _second_chapter(db_session, sample_book):
    chapter = Chapter(book_id=sample_book.id, sequence=2, title="Chapter Two", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)
    return chapter


def test_chapter_temporal_marker_none_when_absent(client, sample_chapter):
    result = _graphql(
        client,
        "query($chapterId: ID!) { chapterTemporalMarker(chapterId: $chapterId) { id } }",
        {"chapterId": sample_chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapterTemporalMarker"] is None


def test_chapter_temporal_marker_scoped_to_one_chapter(
    client, db_session, sample_book, sample_chapter
):
    other_chapter = _second_chapter(db_session, sample_book)
    db_session.add_all(
        [
            ChapterTemporalMarker(
                chapter_id=sample_chapter.id,
                book_id=sample_book.id,
                project_id=sample_book.project_id,
                relation_type=RelationType.ABSOLUTE,
                duration_value=0,
                duration_unit=DurationUnit.DAYS,
            ),
            ChapterTemporalMarker(
                chapter_id=other_chapter.id,
                book_id=sample_book.id,
                project_id=sample_book.project_id,
                relation_type=RelationType.ABSOLUTE,
                duration_value=5,
                duration_unit=DurationUnit.DAYS,
            ),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($chapterId: ID!) { chapterTemporalMarker(chapterId: $chapterId) { chapterId } }",
        {"chapterId": sample_chapter.id},
    )
    assert "errors" not in result
    assert result["data"]["chapterTemporalMarker"]["chapterId"] == str(sample_chapter.id)


def test_temporal_markers_list_scoped_to_project(client, db_session, sample_book, sample_chapter):
    other_chapter = _second_chapter(db_session, sample_book)
    db_session.add_all(
        [
            ChapterTemporalMarker(
                chapter_id=sample_chapter.id,
                book_id=sample_book.id,
                project_id=sample_book.project_id,
                relation_type=RelationType.ABSOLUTE,
                duration_value=0,
                duration_unit=DurationUnit.DAYS,
            ),
            ChapterTemporalMarker(
                chapter_id=other_chapter.id,
                book_id=sample_book.id,
                project_id=sample_book.project_id,
                relation_type=RelationType.ABSOLUTE,
                duration_value=5,
                duration_unit=DurationUnit.DAYS,
            ),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { temporalMarkers(projectId: $projectId) { chapterId } }",
        {"projectId": sample_book.project_id},
    )
    assert "errors" not in result
    assert len(result["data"]["temporalMarkers"]) == 2


def test_create_temporal_marker_absolute_day(client, sample_chapter):
    result = _graphql(
        client,
        """
        mutation($chapterId: ID!, $input: TemporalMarkerCreateInput!) {
          createTemporalMarker(chapterId: $chapterId, input: $input) {
            id
            relationType
            durationValue
            durationUnit
            calculatedStartDay
            calculationError
          }
        }
        """,
        {
            "chapterId": sample_chapter.id,
            "input": {"relationType": "ABSOLUTE", "durationValue": 3, "durationUnit": "DAYS"},
        },
    )
    assert "errors" not in result
    marker = result["data"]["createTemporalMarker"]
    assert marker["relationType"] == "ABSOLUTE"
    assert marker["durationValue"] == 3
    assert marker["durationUnit"] == "DAYS"
    assert marker["calculationError"] is None
    assert marker["calculatedStartDay"] == 3


def test_create_temporal_marker_rejects_duplicate_for_chapter(
    client, db_session, sample_book, sample_chapter
):
    db_session.add(
        ChapterTemporalMarker(
            chapter_id=sample_chapter.id,
            book_id=sample_book.id,
            project_id=sample_book.project_id,
            relation_type=RelationType.ABSOLUTE,
            duration_value=0,
            duration_unit=DurationUnit.DAYS,
        )
    )
    db_session.commit()

    result = _graphql(
        client,
        """
        mutation($chapterId: ID!, $input: TemporalMarkerCreateInput!) {
          createTemporalMarker(chapterId: $chapterId, input: $input) { id }
        }
        """,
        {"chapterId": sample_chapter.id, "input": {"relationType": "ABSOLUTE", "durationValue": 1}},
    )
    assert "errors" in result
    assert "already has a temporal marker" in result["errors"][0]["message"]


def test_create_temporal_marker_validates_missing_relation_target(client, sample_chapter):
    result = _graphql(
        client,
        """
        mutation($chapterId: ID!, $input: TemporalMarkerCreateInput!) {
          createTemporalMarker(chapterId: $chapterId, input: $input) { id }
        }
        """,
        {"chapterId": sample_chapter.id, "input": {"relationType": "AFTER_CHAPTER"}},
    )
    assert "errors" in result
    assert "relation_target_chapter_id" in result["errors"][0]["message"]


def test_create_temporal_marker_chapter_not_found(client):
    result = _graphql(
        client,
        """
        mutation($chapterId: ID!, $input: TemporalMarkerCreateInput!) {
          createTemporalMarker(chapterId: $chapterId, input: $input) { id }
        }
        """,
        {"chapterId": 999999, "input": {"relationType": "ABSOLUTE", "durationValue": 0}},
    )
    assert "errors" in result
    assert "Chapter 999999 not found" in result["errors"][0]["message"]


def test_update_temporal_marker_partial_fields(client, db_session, sample_book, sample_chapter):
    marker = ChapterTemporalMarker(
        chapter_id=sample_chapter.id,
        book_id=sample_book.id,
        project_id=sample_book.project_id,
        relation_type=RelationType.ABSOLUTE,
        duration_value=1,
        duration_unit=DurationUnit.DAYS,
        notes="original notes",
    )
    db_session.add(marker)
    db_session.commit()
    db_session.refresh(marker)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: TemporalMarkerUpdateInput!) {
          updateTemporalMarker(id: $id, input: $input) {
            durationValue
            notes
            calculatedStartDay
          }
        }
        """,
        {"id": marker.id, "input": {"durationValue": 7}},
    )
    assert "errors" not in result
    updated = result["data"]["updateTemporalMarker"]
    assert updated["durationValue"] == 7
    assert updated["notes"] == "original notes"  # untouched, skip-if-none
    assert updated["calculatedStartDay"] == 7


def test_update_temporal_marker_clear_relation_target(
    client, db_session, sample_book, sample_chapter
):
    other_chapter = _second_chapter(db_session, sample_book)
    marker = ChapterTemporalMarker(
        chapter_id=other_chapter.id,
        book_id=sample_book.id,
        project_id=sample_book.project_id,
        relation_type=RelationType.AFTER_CHAPTER,
        relation_target_chapter_id=sample_chapter.id,
        duration_value=1,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add(marker)
    db_session.commit()
    db_session.refresh(marker)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: TemporalMarkerUpdateInput!) {
          updateTemporalMarker(id: $id, input: $input) {
            relationType
            relationTargetChapterId
          }
        }
        """,
        {"id": marker.id, "input": {"relationType": "AFTER_PREVIOUS", "clearRelationTarget": True}},
    )
    assert "errors" not in result
    updated = result["data"]["updateTemporalMarker"]
    assert updated["relationType"] == "AFTER_PREVIOUS"
    assert updated["relationTargetChapterId"] is None


def test_update_temporal_marker_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: TemporalMarkerUpdateInput!) {
          updateTemporalMarker(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"notes": "x"}},
    )
    assert "errors" in result
    assert "Temporal marker 999999 not found" in result["errors"][0]["message"]


def test_delete_temporal_marker(client, db_session, sample_book, sample_chapter):
    marker = ChapterTemporalMarker(
        chapter_id=sample_chapter.id,
        book_id=sample_book.id,
        project_id=sample_book.project_id,
        relation_type=RelationType.ABSOLUTE,
        duration_value=0,
        duration_unit=DurationUnit.DAYS,
    )
    db_session.add(marker)
    db_session.commit()
    db_session.refresh(marker)
    marker_id = marker.id

    result = _graphql(
        client,
        "mutation($id: ID!) { deleteTemporalMarker(id: $id) }",
        {"id": marker_id},
    )
    assert "errors" not in result
    assert result["data"]["deleteTemporalMarker"] is True
    assert db_session.get(ChapterTemporalMarker, marker_id) is None


def test_delete_temporal_marker_not_found(client):
    result = _graphql(
        client,
        "mutation($id: ID!) { deleteTemporalMarker(id: $id) }",
        {"id": 999999},
    )
    assert "errors" in result
    assert "Temporal marker 999999 not found" in result["errors"][0]["message"]
