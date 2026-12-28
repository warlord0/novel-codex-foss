"""Temporal timeline handlers.

Every tool in this module is GraphQL-backed now (Phase 13 -- see
archive/graphql-poc-proposal.md "Phase 13: Timeline computed
views" -- the computed-view queries and the recalculate mutation stayed
REST through Phase 12 as genuinely non-trivial solver/aggregation logic,
revisited once TimelinePage.svelte's multi-call load made the round-trip
case concrete). The solver recalculates positions on every marker change
and contradictions land in calculation_error / the conflicts query rather
than failing the write. Markers written through MCP default to
source="ai" so extractions stay attributable and reviewable.
"""

from typing import Any

from ..utils import (
    chapter_temporal_marker_from_graphql,
    graphql_call,
    timeline_chapter_entry_from_graphql,
    timeline_event_from_graphql,
    timeline_finding_from_graphql,
    unplaced_chapter_from_graphql,
)

# snake_case argument name -> camelCase GraphQL input field name.
_MARKER_FIELD_TO_GRAPHQL = {
    "relation_type": "relationType",
    "relation_target_chapter_id": "relationTargetChapterId",
    "relation_target_event_id": "relationTargetEventId",
    "temporal_relation": "temporalRelation",
    "duration": "duration",
    "duration_value": "durationValue",
    "duration_unit": "durationUnit",
    "chapter_duration_value": "chapterDurationValue",
    "chapter_duration_unit": "chapterDurationUnit",
    "precision": "precision",
    "confidence": "confidence",
    "evidence_quote": "evidenceQuote",
    "notes": "notes",
}

_MARKER_FIELDS_SELECTION = """
    id chapterId bookId projectId seriesId temporalRelation relationType
    relationTargetChapterId relationTargetEventId duration durationValue
    durationUnit chapterDurationValue chapterDurationUnit precision
    confidence evidenceQuote source calculatedStartDay calculatedEndDay
    calculationError notes createdAt updatedAt
"""

_CHAPTER_TEMPORAL_MARKER_QUERY = f"""
query ChapterTemporalMarker($chapterId: ID!) {{
  chapterTemporalMarker(chapterId: $chapterId) {{ {_MARKER_FIELDS_SELECTION} }}
}}
"""

_CREATE_TEMPORAL_MARKER_MUTATION = f"""
mutation CreateTemporalMarker($chapterId: ID!, $input: TemporalMarkerCreateInput!) {{
  createTemporalMarker(chapterId: $chapterId, input: $input) {{ {_MARKER_FIELDS_SELECTION} }}
}}
"""

_UPDATE_TEMPORAL_MARKER_MUTATION = f"""
mutation UpdateTemporalMarker($id: ID!, $input: TemporalMarkerUpdateInput!) {{
  updateTemporalMarker(id: $id, input: $input) {{ {_MARKER_FIELDS_SELECTION} }}
}}
"""

# snake_case argument name -> camelCase GraphQL input field name.
_EVENT_FIELD_TO_GRAPHQL = {
    "description": "description",
    "series_id": "seriesId",
    "calculated_day": "calculatedDay",
    "is_anchor": "isAnchor",
    "source_chapter_id": "sourceChapterId",
}

_EVENT_FIELDS_SELECTION = """
    id projectId seriesId name description calculatedDay isAnchor
    sourceChapterId createdAt updatedAt
"""

_TIMELINE_EVENTS_QUERY = f"""
query TimelineEvents($projectId: ID!, $seriesId: ID, $bookId: ID) {{
  timelineEvents(projectId: $projectId, seriesId: $seriesId, bookId: $bookId) {{
    {_EVENT_FIELDS_SELECTION}
  }}
}}
"""

_TIMELINE_EVENT_QUERY = f"""
query TimelineEvent($id: ID!) {{
  timelineEvent(id: $id) {{ {_EVENT_FIELDS_SELECTION} }}
}}
"""

_CREATE_TIMELINE_EVENT_MUTATION = f"""
mutation CreateTimelineEvent($input: TimelineEventCreateInput!) {{
  createTimelineEvent(input: $input) {{ {_EVENT_FIELDS_SELECTION} }}
}}
"""

_UPDATE_TIMELINE_EVENT_MUTATION = f"""
mutation UpdateTimelineEvent($id: ID!, $input: TimelineEventUpdateInput!) {{
  updateTimelineEvent(id: $id, input: $input) {{ {_EVENT_FIELDS_SELECTION} }}
}}
"""


def _is_error(result: dict[str, Any] | list[Any]) -> bool:
    return isinstance(result, dict) and "error" in result


def _conflict(current: dict[str, Any], expected: str | None) -> dict[str, Any] | None:
    if expected is None:
        return None
    actual = str(current.get("updated_at"))
    if actual != expected:
        return {
            "error": "Conflict: the item has changed since it was last read",
            "expected_updated_at": expected,
            "current_updated_at": actual,
            "hint": "Re-read the event, merge changes, then retry with the new updated_at.",
        }
    return None


async def handle_set_chapter_temporal_marker(
    arguments: dict[str, Any],
) -> dict[str, Any] | list[Any]:
    """Create a chapter's temporal marker, or patch fields on its existing one.

    Only fields actually passed are changed — existing values (including the
    relation target) are left alone unless clear_relation_target=True is
    passed explicitly. relation_type is required to create a new marker but
    optional when patching an existing one.
    """
    chapter_id = arguments["chapter_id"]

    input_payload: dict[str, Any] = {"source": arguments.get("source", "ai")}
    for field, graphql_field in _MARKER_FIELD_TO_GRAPHQL.items():
        if arguments.get(field) is not None:
            input_payload[graphql_field] = arguments[field]

    existing_result = await graphql_call(_CHAPTER_TEMPORAL_MARKER_QUERY, {"chapterId": chapter_id})
    if _is_error(existing_result):
        return existing_result
    existing = existing_result.get("chapterTemporalMarker")

    if existing is not None:
        if arguments.get("clear_relation_target"):
            input_payload["clearRelationTarget"] = True
        result = await graphql_call(
            _UPDATE_TEMPORAL_MARKER_MUTATION, {"id": existing["id"], "input": input_payload}
        )
        if _is_error(result):
            return result
        return chapter_temporal_marker_from_graphql(result["updateTemporalMarker"])

    if "relationType" not in input_payload:
        return {
            "error": "relation_type is required to create a new temporal marker.",
            "hint": "Only omit relation_type when patching a chapter that already has a marker.",
        }
    result = await graphql_call(
        _CREATE_TEMPORAL_MARKER_MUTATION, {"chapterId": chapter_id, "input": input_payload}
    )
    if _is_error(result):
        return result
    return chapter_temporal_marker_from_graphql(result["createTemporalMarker"])


async def handle_create_timeline_event(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Create a named timeline event, refusing near-duplicate names in the project."""
    project_id = arguments["project_id"]
    name = arguments["name"]

    existing_result = await graphql_call(_TIMELINE_EVENTS_QUERY, {"projectId": project_id})
    if _is_error(existing_result):
        return existing_result
    for event in existing_result.get("timelineEvents", []):
        if str(event.get("name", "")).strip().lower() == name.strip().lower():
            mapped = timeline_event_from_graphql(event)
            return {
                "error": f"An event named '{mapped['name']}' already exists (id {mapped['id']})",
                "hint": "Reference the existing event instead of creating a duplicate.",
                "existing_event": mapped,
            }

    input_payload: dict[str, Any] = {"projectId": project_id, "name": name}
    for field, graphql_field in _EVENT_FIELD_TO_GRAPHQL.items():
        if arguments.get(field) is not None:
            input_payload[graphql_field] = arguments[field]

    result = await graphql_call(_CREATE_TIMELINE_EVENT_MUTATION, {"input": input_payload})
    if _is_error(result):
        return result
    return timeline_event_from_graphql(result["createTimelineEvent"])


async def handle_update_timeline_event(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Patch fields on an existing timeline event (create_timeline_event has no edit path)."""
    event_id = arguments["event_id"]

    current_result = await graphql_call(_TIMELINE_EVENT_QUERY, {"id": event_id})
    if _is_error(current_result):
        return current_result
    current = current_result.get("timelineEvent")
    if current is None:
        return {"error": f"Timeline event {event_id} not found"}
    current = timeline_event_from_graphql(current)
    conflict = _conflict(current, arguments.get("expected_updated_at"))
    if conflict:
        return conflict

    input_payload: dict[str, Any] = {}
    if "name" in arguments:
        input_payload["name"] = arguments["name"]
    for field, graphql_field in _EVENT_FIELD_TO_GRAPHQL.items():
        if field in arguments:
            input_payload[graphql_field] = arguments[field]
    if not input_payload:
        return {"error": "Nothing to update: provide at least one field to change"}

    result = await graphql_call(
        _UPDATE_TIMELINE_EVENT_MUTATION, {"id": event_id, "input": input_payload}
    )
    if _is_error(result):
        return result
    return timeline_event_from_graphql(result["updateTimelineEvent"])


_DELETE_TIMELINE_EVENT_MUTATION = """
mutation DeleteTimelineEvent($id: ID!) { deleteTimelineEvent(id: $id) }
"""


async def handle_delete_timeline_event(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Delete a timeline event.

    Both expected_updated_at and name are mandatory, so a wrong ID or a stale
    read cannot delete an event.
    """
    event_id = arguments["event_id"]
    expected_updated_at = arguments.get("expected_updated_at")
    name = arguments.get("name")
    if not expected_updated_at or name is None:
        return {"error": "delete_timeline_event requires expected_updated_at and name"}

    current_result = await graphql_call(_TIMELINE_EVENT_QUERY, {"id": event_id})
    if _is_error(current_result):
        return current_result
    current = current_result.get("timelineEvent")
    if current is None:
        return {"error": f"Timeline event {event_id} not found"}
    current = timeline_event_from_graphql(current)
    conflict = _conflict(current, expected_updated_at)
    if conflict:
        return conflict
    if current["name"] != name:
        return {
            "error": f"Name mismatch: event {event_id} is named {current['name']!r}",
            "hint": "Check this is the event the user asked to delete before retrying.",
        }

    result = await graphql_call(_DELETE_TIMELINE_EVENT_MUTATION, {"id": event_id})
    if _is_error(result):
        return result
    return {"deleted": True, "event_id": event_id, "name": name}


_CHAPTER_ENTRY_FIELDS_SELECTION = """
    chapterId bookId bookTitle chapterTitle sequence calculatedStartDay
    calculatedEndDay relationType precision confidence source
"""

# One document, three top-level fields sharing the same (projectId,
# seriesId, bookId) scope -- the actual round-trip-collapsing win this
# migration was weighed against and deferred in Phase 12 (TimelinePage.svelte's
# own load already fires these as separate REST/GraphQL calls via
# Promise.all; MCP's get_timeline now gets all three in the one HTTP call
# instead of three).
_GET_TIMELINE_QUERY = f"""
query GetTimeline($projectId: ID!, $seriesId: ID, $bookId: ID) {{
  chronologicalTimeline(projectId: $projectId, seriesId: $seriesId, bookId: $bookId) {{
    day
    chapters {{ {_CHAPTER_ENTRY_FIELDS_SELECTION} }}
  }}
  timelineEvents(projectId: $projectId, seriesId: $seriesId, bookId: $bookId) {{
    {_EVENT_FIELDS_SELECTION}
  }}
  unplacedChapters(projectId: $projectId, seriesId: $seriesId, bookId: $bookId) {{
    chapterId bookId bookTitle chapterTitle sequence reason calculationError
  }}
}}
"""

_TIMELINE_CONFLICTS_QUERY = """
query TimelineConflicts($projectId: ID!, $gapWarningDays: Int) {
  timelineConflicts(projectId: $projectId, gapWarningDays: $gapWarningDays) {
    valid
    errors { chapterId chapterTitle type message }
    warnings { chapterId chapterTitle type message }
  }
}
"""

_RECALCULATE_TIMELINE_MUTATION = """
mutation RecalculateTimeline($projectId: ID!) {
  recalculateTimeline(projectId: $projectId) {
    message successCount errorCount
    errors { chapterId error }
  }
}
"""


async def handle_get_timeline(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Chronological timeline for a project, with events and the unplaced tray alongside."""
    project_id = arguments["project_id"]
    variables = {
        "projectId": project_id,
        "seriesId": arguments.get("series_id"),
        "bookId": arguments.get("book_id"),
    }

    result = await graphql_call(_GET_TIMELINE_QUERY, variables)
    if _is_error(result):
        return result

    return {
        "timeline": [
            {
                "day": group["day"],
                "chapters": [timeline_chapter_entry_from_graphql(c) for c in group["chapters"]],
            }
            for group in result["chronologicalTimeline"]
        ],
        "events": [timeline_event_from_graphql(e) for e in result["timelineEvents"]],
        "unplaced_chapters": [unplaced_chapter_from_graphql(u) for u in result["unplacedChapters"]],
    }


async def handle_get_timeline_conflicts(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Continuity findings: calculation errors, broken references, gaps, unmarked chapters."""
    project_id = arguments["project_id"]
    variables: dict[str, Any] = {"projectId": project_id}
    # gapWarningDays has an SDL default (180) -- an explicit null variable
    # would override that default rather than falling back to it (the same
    # omitted-vs-null pitfall documented elsewhere in this codebase), so
    # the key is only included when actually provided.
    if arguments.get("gap_warning_days") is not None:
        variables["gapWarningDays"] = arguments["gap_warning_days"]

    result = await graphql_call(_TIMELINE_CONFLICTS_QUERY, variables)
    if _is_error(result):
        return result

    conflicts = result["timelineConflicts"]
    return {
        "valid": conflicts["valid"],
        "errors": [timeline_finding_from_graphql(e) for e in conflicts["errors"]],
        "warnings": [timeline_finding_from_graphql(w) for w in conflicts["warnings"]],
    }


async def handle_recalculate_timeline(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Re-run the solver across a whole project's relation graph."""
    project_id = arguments["project_id"]
    result = await graphql_call(_RECALCULATE_TIMELINE_MUTATION, {"projectId": project_id})
    if _is_error(result):
        return result

    recalc = result["recalculateTimeline"]
    return {
        "message": recalc["message"],
        "success_count": recalc["successCount"],
        "error_count": recalc["errorCount"],
        "errors": [
            {"chapter_id": int(e["chapterId"]), "error": e["error"]} for e in recalc["errors"]
        ],
    }
