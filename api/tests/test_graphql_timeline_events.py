"""Tests for the TimelineEvent GraphQL queries and mutations (Phase 12 --
see archive/graphql-poc-proposal.md's timeline events bite).

No delete tests -- REST's DELETE /timeline-events/{id} has zero real
callers (no frontend UI, no MCP tool), so no deleteTimelineEvent
mutation was built to test.
"""

from models import (
    Book,
    Chapter,
    ChapterTemporalMarker,
    Project,
    RelationType,
    TimelineEvent,
)


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def test_timeline_events_scoped_to_project(client, db_session, sample_project):
    other_project = Project(title="Other Project")
    db_session.add(other_project)
    db_session.commit()
    db_session.refresh(other_project)

    db_session.add_all(
        [
            TimelineEvent(project_id=sample_project.id, name="The Battle", calculated_day=10),
            TimelineEvent(project_id=other_project.id, name="Unrelated Event", calculated_day=1),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { timelineEvents(projectId: $projectId) { name } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    names = [e["name"] for e in result["data"]["timelineEvents"]]
    assert names == ["The Battle"]


def test_timeline_events_ordered_by_calculated_day(client, db_session, sample_project):
    db_session.add_all(
        [
            TimelineEvent(project_id=sample_project.id, name="Later", calculated_day=20),
            TimelineEvent(project_id=sample_project.id, name="Earlier", calculated_day=5),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { timelineEvents(projectId: $projectId) { name } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    names = [e["name"] for e in result["data"]["timelineEvents"]]
    assert names == ["Earlier", "Later"]


def test_timeline_events_filtered_by_book_id(client, db_session, sample_project, sample_book):
    other_book = Book(title="Other Book", project_id=sample_project.id, word_count=0)
    db_session.add(other_book)
    db_session.commit()
    db_session.refresh(other_book)

    chapter_in_book = Chapter(book_id=sample_book.id, sequence=1, title="Ch1", word_count=0)
    chapter_in_other = Chapter(book_id=other_book.id, sequence=1, title="OtherCh1", word_count=0)
    db_session.add_all([chapter_in_book, chapter_in_other])
    db_session.commit()
    db_session.refresh(chapter_in_book)
    db_session.refresh(chapter_in_other)

    db_session.add_all(
        [
            TimelineEvent(
                project_id=sample_project.id,
                name="In Book",
                source_chapter_id=chapter_in_book.id,
            ),
            TimelineEvent(
                project_id=sample_project.id,
                name="In Other Book",
                source_chapter_id=chapter_in_other.id,
            ),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!, $bookId: ID) { timelineEvents(projectId: $projectId, bookId: $bookId) { name } }",
        {"projectId": sample_project.id, "bookId": sample_book.id},
    )
    assert "errors" not in result
    names = [e["name"] for e in result["data"]["timelineEvents"]]
    assert names == ["In Book"]


def test_timeline_event_single_lookup(client, db_session, sample_project):
    event = TimelineEvent(project_id=sample_project.id, name="Anchor", is_anchor=True)
    db_session.add(event)
    db_session.commit()
    db_session.refresh(event)

    result = _graphql(
        client,
        "query($id: ID!) { timelineEvent(id: $id) { name isAnchor } }",
        {"id": event.id},
    )
    assert "errors" not in result
    assert result["data"]["timelineEvent"]["name"] == "Anchor"
    assert result["data"]["timelineEvent"]["isAnchor"] is True


def test_timeline_event_not_found(client):
    result = _graphql(
        client,
        "query($id: ID!) { timelineEvent(id: $id) { id } }",
        {"id": 999999},
    )
    assert "errors" not in result
    assert result["data"]["timelineEvent"] is None


def test_create_timeline_event(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: TimelineEventCreateInput!) {
          createTimelineEvent(input: $input) {
            id name isAnchor calculatedDay
          }
        }
        """,
        {"input": {"projectId": sample_project.id, "name": "The Founding", "isAnchor": True}},
    )
    assert "errors" not in result
    event = result["data"]["createTimelineEvent"]
    assert event["name"] == "The Founding"
    assert event["isAnchor"] is True
    assert event["calculatedDay"] is None


def test_create_timeline_event_defaults_is_anchor_false(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: TimelineEventCreateInput!) {
          createTimelineEvent(input: $input) { isAnchor }
        }
        """,
        {"input": {"projectId": sample_project.id, "name": "Minor Event"}},
    )
    assert "errors" not in result
    assert result["data"]["createTimelineEvent"]["isAnchor"] is False


def test_create_timeline_event_project_not_found(client):
    result = _graphql(
        client,
        """
        mutation($input: TimelineEventCreateInput!) {
          createTimelineEvent(input: $input) { id }
        }
        """,
        {"input": {"projectId": 999999, "name": "Ghost Event"}},
    )
    assert "errors" in result
    assert "Project 999999 not found" in result["errors"][0]["message"]


def test_update_timeline_event_partial_fields(client, db_session, sample_project):
    event = TimelineEvent(
        project_id=sample_project.id, name="Original", description="Old description"
    )
    db_session.add(event)
    db_session.commit()
    db_session.refresh(event)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: TimelineEventUpdateInput!) {
          updateTimelineEvent(id: $id, input: $input) { name description }
        }
        """,
        {"id": event.id, "input": {"name": "Renamed"}},
    )
    assert "errors" not in result
    updated = result["data"]["updateTimelineEvent"]
    assert updated["name"] == "Renamed"
    assert updated["description"] == "Old description"  # untouched, skip-if-none


def test_update_timeline_event_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: TimelineEventUpdateInput!) {
          updateTimelineEvent(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"name": "x"}},
    )
    assert "errors" in result
    assert "Timeline event 999999 not found" in result["errors"][0]["message"]


_DELETE = "mutation($id: ID!) { deleteTimelineEvent(id: $id) }"


def test_delete_timeline_event(client, db_session, sample_project):
    event = TimelineEvent(project_id=sample_project.id, name="Gone")
    db_session.add(event)
    db_session.commit()
    event_id = event.id

    result = _graphql(client, _DELETE, {"id": event_id})
    assert "errors" not in result
    assert db_session.query(TimelineEvent).filter_by(id=event_id).one_or_none() is None


def test_delete_timeline_event_refused_when_markers_target_it(client, db_session, sample_book):
    event = TimelineEvent(project_id=sample_book.project_id, name="Anchor")
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="Dependent")
    db_session.add_all([event, chapter])
    db_session.commit()
    db_session.add(
        ChapterTemporalMarker(
            chapter_id=chapter.id,
            book_id=sample_book.id,
            project_id=sample_book.project_id,
            relation_type=RelationType.AFTER_EVENT,
            relation_target_event_id=event.id,
        )
    )
    db_session.commit()

    result = _graphql(client, _DELETE, {"id": event.id})
    assert f"depend on it: {chapter.id}." in result["errors"][0]["message"]
    assert db_session.get(TimelineEvent, event.id) is not None


def test_delete_timeline_event_not_found(client):
    result = _graphql(client, _DELETE, {"id": 999999})
    assert "Timeline event 999999 not found" in result["errors"][0]["message"]
