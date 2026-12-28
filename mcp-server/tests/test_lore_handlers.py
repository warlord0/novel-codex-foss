"""Unit tests for the MCP lore handlers (API calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import lore


def _run(coro):
    return asyncio.run(coro)


def _graphql_document(content: str, title: str = "Doc") -> dict:
    """A GraphQL loreDocument response shaped exactly as the real query
    returns it -- every field the query selects, camelCase, since
    lore_document_from_graphql accesses several of them without .get()."""
    return {
        "loreDocument": {
            "id": "1",
            "projectId": "1",
            "folderId": None,
            "title": title,
            "content": content,
            "position": 0,
            "isArchived": False,
            "createdAt": "2026-01-01T00:00:00",
            "updatedAt": "2026-01-01T00:00:00",
        }
    }


def test_get_lore_document_returns_short_content_untouched():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return _graphql_document("hello world", "Short Doc")

    with patch.object(lore, "graphql_call", side_effect=fake_graphql_call):
        result = _run(lore.handle_get_lore_document({"document_id": 1}))

    assert result["content"] == "hello world"  # nosec
    assert "_preview_truncated" not in result  # nosec


def test_get_lore_document_auto_truncates_oversized_content():
    huge = "a" * 139544

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return _graphql_document(huge, "Vril - Discussion")

    with patch.object(lore, "graphql_call", side_effect=fake_graphql_call):
        result = _run(lore.handle_get_lore_document({"document_id": 1}))

    assert len(result["content"]) < len(huge)  # nosec
    assert result["_preview_truncated"] is True  # nosec
    assert result["_original_length"] == len(huge)  # nosec


def test_get_lore_document_preview_only_forces_short_preview():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return _graphql_document("x" * 1000)

    with patch.object(lore, "graphql_call", side_effect=fake_graphql_call):
        result = _run(lore.handle_get_lore_document({"document_id": 1, "preview_only": True}))

    assert len(result["content"]) == 503  # 500 + "..."  # nosec
    assert result["_preview_truncated"] is True  # nosec


def test_get_lore_document_respects_custom_max_length():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return _graphql_document("x" * 1000)

    with patch.object(lore, "graphql_call", side_effect=fake_graphql_call):
        result = _run(lore.handle_get_lore_document({"document_id": 1, "max_length": 50}))

    assert len(result["content"]) == 53  # 50 + "..."  # nosec


def test_get_lore_document_not_found_returns_error():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"loreDocument": None}

    with patch.object(lore, "graphql_call", side_effect=fake_graphql_call):
        result = _run(lore.handle_get_lore_document({"document_id": 999999}))

    assert "error" in result  # nosec
