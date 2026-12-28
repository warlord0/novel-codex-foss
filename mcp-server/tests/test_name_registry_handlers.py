"""Unit tests for the name registry MCP handlers (GraphQL calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import name_registry


def _run(coro):
    return asyncio.run(coro)


def _availability_response(status="new", matched_to=None, matched_character_id=None):
    return {
        "checkNameAvailability": {
            "name": "Marcus Steele",
            "status": status,
            "matchedTo": matched_to,
            "matchedCharacterId": matched_character_id,
        }
    }


def test_check_name_availability_posts_project_and_name():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return _availability_response()

    with patch.object(name_registry, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            name_registry.handle_check_name_availability({"project_id": 1, "name": "Marcus Steele"})
        )

    query, variables = calls[0]
    assert "checkNameAvailability" in query  # nosec
    assert variables == {"projectId": 1, "name": "Marcus Steele"}  # nosec
    assert result["status"] == "new"  # nosec


def test_check_name_availability_requires_project_id_or_all_projects():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        raise AssertionError("graphql_call should not be reached")

    with patch.object(name_registry, "graphql_call", side_effect=fake_graphql_call):
        result = _run(name_registry.handle_check_name_availability({"name": "Marcus Steele"}))

    assert "Provide project_id" in result["error"]  # nosec


def test_check_name_availability_all_projects_checks_each_and_flags_collisions():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        if "ListProjects" in query:
            return {
                "projects": [{"id": "1", "title": "Series A"}, {"id": "2", "title": "Series B"}]
            }
        # project 1 has a collision, project 2 doesn't
        if variables["projectId"] == 1:
            return _availability_response(status="known", matched_to="Marcus Steele")
        return _availability_response()

    with patch.object(name_registry, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            name_registry.handle_check_name_availability(
                {"name": "Marcus Steele", "all_projects": True}
            )
        )

    project_calls = [c for c in calls if "checkNameAvailability" in c[0]]
    assert len(project_calls) == 2  # nosec
    assert result["checked_projects"] == 2  # nosec
    assert len(result["collisions"]) == 1  # nosec
    assert result["collisions"][0]["project_id"] == 1  # nosec
    assert result["results"][1]["project_id"] == 2  # nosec
    assert result["results"][1]["status"] == "new"  # nosec


def test_search_name_registry_filters_by_query_client_side():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {
            "nameRegistry": [
                _entry("Elena Belikova"),
                _entry("Elena Baranova"),
                _entry("Dave Anderson"),
            ]
        }

    with patch.object(name_registry, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            name_registry.handle_search_name_registry({"project_id": 1, "query": "elena"})
        )

    assert len(result) == 2  # nosec
    assert all("elena" in r["name"].lower() for r in result)  # nosec


def test_search_name_registry_passes_through_optional_params():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append(variables)
        return {"nameRegistry": []}

    with patch.object(name_registry, "graphql_call", side_effect=fake_graphql_call):
        _run(
            name_registry.handle_search_name_registry(
                {"project_id": 1, "include_ignored": True, "limit": 10}
            )
        )

    assert calls[0] == {"projectId": 1, "includeIgnored": True, "limit": 10}  # nosec


def _entry(name: str) -> dict[str, object]:
    return {
        "id": "1",
        "projectId": "1",
        "name": name,
        "occurrences": 1,
        "status": "new",
        "matchedCharacterId": None,
        "matchedCharacterName": None,
        "firstSeen": None,
        "ignored": False,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
