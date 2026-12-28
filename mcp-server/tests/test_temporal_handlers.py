"""Unit tests for the MCP temporal timeline handlers (API calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import temporal


def _run(coro):
    return asyncio.run(coro)


def _marker_response(field="updateTemporalMarker", **overrides):
    marker = {
        "id": "9",
        "chapterId": "5",
        "bookId": "1",
        "projectId": "1",
        "seriesId": None,
        "temporalRelation": None,
        "relationType": "AFTER_PREVIOUS",
        "relationTargetChapterId": None,
        "relationTargetEventId": None,
        "duration": None,
        "durationValue": None,
        "durationUnit": None,
        "chapterDurationValue": None,
        "chapterDurationUnit": None,
        "precision": None,
        "confidence": None,
        "evidenceQuote": None,
        "source": "ai",
        "calculatedStartDay": None,
        "calculatedEndDay": None,
        "calculationError": None,
        "notes": None,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    marker.update(overrides)
    return {field: marker}


def test_set_marker_patch_does_not_clear_target_by_default():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "chapterTemporalMarker" in query:
            return {"chapterTemporalMarker": {"id": "9", "relationTargetChapterId": "3"}}
        return _marker_response(relationTargetChapterId="3")

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_set_chapter_temporal_marker({"chapter_id": 5, "confidence": "HIGH"})
        )

    update_call = next(c for c in calls if "UpdateTemporalMarker" in c[0])
    assert "clearRelationTarget" not in update_call[1]["input"]  # nosec
    assert update_call[1]["input"]["confidence"] == "HIGH"  # nosec
    assert "error" not in result  # nosec


def test_set_marker_patch_clears_target_when_explicit():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "chapterTemporalMarker" in query:
            return {"chapterTemporalMarker": {"id": "9", "relationTargetChapterId": "3"}}
        return _marker_response()

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        _run(
            temporal.handle_set_chapter_temporal_marker(
                {"chapter_id": 5, "clear_relation_target": True}
            )
        )

    update_call = next(c for c in calls if "UpdateTemporalMarker" in c[0])
    assert update_call[1]["input"]["clearRelationTarget"] is True  # nosec


def test_set_marker_create_requires_relation_type():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"chapterTemporalMarker": None}

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_set_chapter_temporal_marker({"chapter_id": 5}))

    assert "relation_type is required" in result["error"]  # nosec


def test_set_marker_create_succeeds_with_relation_type():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "chapterTemporalMarker" in query:
            return {"chapterTemporalMarker": None}
        return _marker_response(field="createTemporalMarker")

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_set_chapter_temporal_marker(
                {"chapter_id": 5, "relation_type": "AFTER_PREVIOUS"}
            )
        )

    create_call = next(c for c in calls if "CreateTemporalMarker" in c[0])
    assert create_call[1]["input"]["relationType"] == "AFTER_PREVIOUS"  # nosec
    assert create_call[1]["chapterId"] == 5  # nosec
    assert "error" not in result  # nosec


def test_create_timeline_event_rejects_duplicate_name():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {
            "timelineEvents": [
                {
                    "id": "3",
                    "projectId": "1",
                    "seriesId": None,
                    "name": "The Battle",
                    "description": None,
                    "calculatedDay": None,
                    "isAnchor": False,
                    "sourceChapterId": None,
                    "createdAt": "t",
                    "updatedAt": "t",
                }
            ]
        }

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_create_timeline_event({"project_id": 1, "name": "the battle"})
        )

    assert "already exists" in result["error"]  # nosec
    assert result["existing_event"]["id"] == 3  # nosec


def test_create_timeline_event_succeeds():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "CreateTimelineEvent" in query:
            return _event_response(field="createTimelineEvent", name="The Founding")
        return {"timelineEvents": []}

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_create_timeline_event(
                {"project_id": 1, "name": "The Founding", "is_anchor": True}
            )
        )

    create_call = next(c for c in calls if "CreateTimelineEvent" in c[0])
    assert create_call[1]["input"]["isAnchor"] is True  # nosec
    assert "error" not in result  # nosec


def _event_response(field="updateTimelineEvent", **overrides):
    event = {
        "id": "4",
        "projectId": "1",
        "seriesId": None,
        "name": "Old Name",
        "description": None,
        "calculatedDay": None,
        "isAnchor": False,
        "sourceChapterId": None,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "t",
    }
    event.update(overrides)
    return {field: event}


def _timeline_chapter_entry(**overrides):
    entry = {
        "chapterId": "1",
        "bookId": "1",
        "bookTitle": "Book",
        "chapterTitle": "Chapter",
        "sequence": 1,
        "calculatedStartDay": 0,
        "calculatedEndDay": 1,
        "relationType": "ABSOLUTE",
        "precision": None,
        "confidence": None,
        "source": "user",
    }
    entry.update(overrides)
    return entry


def test_get_timeline_forwards_scope_and_maps_all_three_fields():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "chronologicalTimeline": [{"day": 0, "chapters": [_timeline_chapter_entry()]}],
            "timelineEvents": [],
            "unplacedChapters": [
                {
                    "chapterId": "2",
                    "bookId": "1",
                    "bookTitle": "Book",
                    "chapterTitle": "Unplaced",
                    "sequence": 2,
                    "reason": "no_marker",
                    "calculationError": None,
                }
            ],
        }

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_get_timeline({"project_id": 1, "book_id": 7}))

    assert calls[0][1] == {"projectId": 1, "seriesId": None, "bookId": 7}  # nosec
    assert result["timeline"][0]["day"] == 0  # nosec
    assert result["timeline"][0]["chapters"][0]["chapter_id"] == 1  # nosec
    assert result["events"] == []  # nosec
    assert result["unplaced_chapters"][0]["chapter_id"] == 2  # nosec
    assert result["unplaced_chapters"][0]["reason"] == "no_marker"  # nosec


def test_get_timeline_conflicts_omits_gap_warning_days_when_not_provided():
    """gapWarningDays has an SDL default (180) -- passing an explicit null
    variable would override it instead of falling back, so the key must be
    left out of variables entirely rather than sent as None."""
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append(variables)
        return {"timelineConflicts": {"valid": True, "errors": [], "warnings": []}}

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_get_timeline_conflicts({"project_id": 1}))

    assert calls[0] == {"projectId": 1}  # nosec, gapWarningDays omitted, not null
    assert result["valid"] is True  # nosec


def test_get_timeline_conflicts_passes_gap_warning_days_when_given():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append(variables)
        return {
            "timelineConflicts": {
                "valid": False,
                "errors": [
                    {
                        "chapterId": "3",
                        "chapterTitle": "C3",
                        "type": "calculation_error",
                        "message": "bad",
                    }
                ],
                "warnings": [],
            }
        }

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_get_timeline_conflicts({"project_id": 1, "gap_warning_days": 30})
        )

    assert calls[0] == {"projectId": 1, "gapWarningDays": 30}  # nosec
    assert result["valid"] is False  # nosec
    assert result["errors"][0]["chapter_id"] == 3  # nosec


def test_recalculate_timeline_maps_response():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert variables == {"projectId": 1}  # nosec
        return {
            "recalculateTimeline": {
                "message": "Timeline recalculation complete",
                "successCount": 5,
                "errorCount": 1,
                "errors": [{"chapterId": "9", "error": "circular"}],
            }
        }

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_recalculate_timeline({"project_id": 1}))

    assert result["success_count"] == 5  # nosec
    assert result["error_count"] == 1  # nosec
    assert result["errors"] == [{"chapter_id": 9, "error": "circular"}]  # nosec


def test_update_timeline_event_patches_only_given_fields():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "query TimelineEvent(" in query:
            return _event_response(field="timelineEvent")
        return _event_response(calculatedDay=12)

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_update_timeline_event({"event_id": 4, "calculated_day": 12}))

    update_call = next(c for c in calls if "UpdateTimelineEvent" in c[0])
    assert update_call[1]["input"] == {"calculatedDay": 12}  # nosec
    assert "error" not in result  # nosec


def test_update_timeline_event_conflict_rejected():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert "Mutation" not in query  # the update mutation must never fire  # nosec
        return _event_response(field="timelineEvent", updatedAt="2026-07-15T10:00:00")

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            temporal.handle_update_timeline_event(
                {"event_id": 4, "name": "New", "expected_updated_at": "2026-07-15T09:00:00"}
            )
        )

    assert "Conflict" in result["error"]  # nosec


def test_update_timeline_event_requires_a_field():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return _event_response(field="timelineEvent")

    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_update_timeline_event({"event_id": 4}))

    assert "Nothing to update" in result["error"]  # nosec


def _delete_event(**overrides):
    """Run handle_delete_timeline_event against a fake event; return (result, mutated)."""
    mutated = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        if "DeleteTimelineEvent" in query:
            mutated.append(variables)
            return {"deleteTimelineEvent": True}
        return {
            "timelineEvent": {
                "id": "51",
                "projectId": "7",
                "seriesId": None,
                "name": "Landing",
                "description": None,
                "calculatedDay": 1,
                "isAnchor": False,
                "sourceChapterId": None,
                "createdAt": "t0",
                "updatedAt": "t1",
            }
        }

    arguments = {"event_id": 51, "name": "Landing", "expected_updated_at": "t1", **overrides}
    with patch.object(temporal, "graphql_call", side_effect=fake_graphql_call):
        result = _run(temporal.handle_delete_timeline_event(arguments))
    return result, mutated


def test_delete_event_with_matching_name_and_timestamp():
    result, mutated = _delete_event()
    assert result["deleted"] is True and mutated == [{"id": 51}]  # nosec


def test_delete_event_rejects_wrong_name_stale_read_and_missing_confirmation():
    for overrides in ({"name": "Other"}, {"expected_updated_at": "t0"}, {"name": None}):
        result, mutated = _delete_event(**overrides)
        assert "error" in result and mutated == []  # nosec
