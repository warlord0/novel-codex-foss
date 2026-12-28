"""Unit tests for the MCP character search/detail handlers (GraphQL calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import characters


def _run(coro):
    return asyncio.run(coro)


def _graphql_character(**overrides):
    character = {
        "id": "2",
        "projectId": "1",
        "name": "Character",
        "aliases": None,
        "description": None,
        "skipInCharacterFinder": False,
        "isFavourite": False,
        "portraitImage": None,
        "portraitX": 50.0,
        "portraitY": 20.0,
        "portraitZoom": 1.0,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    character.update(overrides)
    return character


def test_search_characters_summary_mode_filters_fields():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert "americanSpellingsCount" not in query  # nosec
        return {
            "characters": [
                _graphql_character(id="5", projectId="1", name="Alice", description="A hero")
            ]
        }

    with patch.object(characters, "graphql_call", side_effect=fake_graphql_call):
        result = _run(characters.handle_search_characters({"project_id": 1}))

    # summary_only defaults True -- only id/name/project_id survive.
    assert set(result["items"][0].keys()) == {"id", "name", "project_id"}  # nosec
    assert result["items"][0]["id"] == 5  # nosec
    assert result["pagination"]["returned"] == 1  # nosec


def test_search_characters_full_fields_when_not_summary():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"characters": [_graphql_character(id="5", name="Alice", description="A hero")]}

    with patch.object(characters, "graphql_call", side_effect=fake_graphql_call):
        result = _run(characters.handle_search_characters({"project_id": 1, "summary_only": False}))

    assert result["items"][0]["description"] == "A hero"  # nosec


def test_get_character_details_not_found():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"character": None}

    with patch.object(characters, "graphql_call", side_effect=fake_graphql_call):
        result = _run(characters.handle_get_character_details({"character_id": 999}))

    assert "not found" in result["error"]  # nosec


def test_get_character_details_maps_response():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert variables == {"id": 5}  # nosec
        return {"character": _graphql_character(id="5", name="Alice", aliases="Al", bookIds=["3"])}

    with patch.object(characters, "graphql_call", side_effect=fake_graphql_call):
        result = _run(characters.handle_get_character_details({"character_id": 5}))

    assert result["id"] == 5  # nosec
    assert result["name"] == "Alice"  # nosec
    assert result["aliases"] == "Al"  # nosec
    assert result["american_spellings_count"] is None  # nosec
    assert result["books"] == [3]  # nosec, retired get_character_with_books -- folded in here


def test_get_character_details_applies_field_filter():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {
            "character": _graphql_character(id="5", name="Alice", description="A hero", bookIds=[])
        }

    with patch.object(characters, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            characters.handle_get_character_details({"character_id": 5, "fields": ["id", "name"]})
        )

    assert set(result.keys()) == {"id", "name"}  # nosec
