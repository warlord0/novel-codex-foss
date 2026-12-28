"""Unit tests for the MCP batch handlers (API calls mocked).

handle_get_characters_batch used to loop and call api_call(f"/characters/{id}")
once per ID -- an N+1 round trip, the same shape handle_get_lore_documents_batch
already had fixed via a batched GraphQL query. This covers the fix: one
charactersByIds call instead of N individual ones.
"""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import batch


def _run(coro):
    return asyncio.run(coro)


def _graphql_character(char_id: str, name: str) -> dict:
    """A GraphQL Character object shaped exactly as charactersByIds
    returns it -- every field character_from_graphql accesses without
    .get(), camelCase."""
    return {
        "id": char_id,
        "projectId": "1",
        "name": name,
        "aliases": None,
        "description": None,
        "skipInCharacterFinder": False,
        "isFavourite": False,
        "portraitImage": None,
        "portraitX": 50.0,
        "portraitY": 20.0,
        "portraitZoom": 1.0,
        "createdAt": "2026-01-01T00:00:00",
        "updatedAt": "2026-01-01T00:00:00",
    }


def test_get_characters_batch_maps_results_summary_only():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert variables == {"ids": [1, 2]}  # nosec
        return {
            "charactersByIds": [
                _graphql_character("1", "Alice"),
                _graphql_character("2", "Bob"),
            ]
        }

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        result = _run(batch.handle_get_characters_batch({"character_ids": [1, 2]}))

    assert result["total"] == 2  # nosec
    # filter_fields preserves the source dict's own key order (id,
    # project_id, name, ... in character_from_graphql), not the filter
    # list's order.
    assert result["items"] == [
        {"id": 1, "project_id": 1, "name": "Alice"},
        {"id": 2, "project_id": 1, "name": "Bob"},
    ]  # nosec -- summary_only defaults True: id/name/project_id only


def test_get_characters_batch_one_graphql_call_not_n():
    """The actual bug being fixed: confirm exactly one graphql_call happens
    regardless of how many IDs are requested."""
    call_count = 0

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        nonlocal call_count
        call_count += 1
        return {
            "charactersByIds": [_graphql_character(str(i), f"Char{i}") for i in variables["ids"]]
        }

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        _run(batch.handle_get_characters_batch({"character_ids": [1, 2, 3, 4, 5]}))

    assert call_count == 1  # nosec


def test_get_characters_batch_missing_ids_silently_skipped():
    """Same "silently skip missing ones" behavior the REST loop had --
    charactersByIds just omits IDs that don't exist, no error per-ID."""

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        # Only id "1" exists; "999" is silently absent, matching
        # charactersByIds' resolver (a plain .filter(Character.id.in_(...))).
        return {"charactersByIds": [_graphql_character("1", "Alice")]}

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        result = _run(batch.handle_get_characters_batch({"character_ids": [1, 999]}))

    assert result["total"] == 1  # nosec
    assert result["items"][0]["name"] == "Alice"  # nosec


def test_get_characters_batch_explicit_fields():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"charactersByIds": [_graphql_character("1", "Alice")]}

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            batch.handle_get_characters_batch(
                {"character_ids": [1], "fields": ["id", "description"]}
            )
        )

    assert result["items"] == [{"id": 1, "description": None}]  # nosec


def test_get_characters_batch_propagates_graphql_error():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"error": "GraphQL request failed"}

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        result = _run(batch.handle_get_characters_batch({"character_ids": [1]}))

    assert "error" in result  # nosec


def test_get_characters_batch_empty_result():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"charactersByIds": []}

    with patch.object(batch, "graphql_call", side_effect=fake_graphql_call):
        result = _run(batch.handle_get_characters_batch({"character_ids": [999]}))

    assert result == {"items": [], "total": 0}  # nosec
