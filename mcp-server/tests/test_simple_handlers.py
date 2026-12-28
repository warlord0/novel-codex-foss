"""Unit tests for the MCP simple (read-only) tool handlers (API calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import simple


def _run(coro):
    return asyncio.run(coro)


def _graphql_book(**overrides):
    """A full GraphQL Book shape (camelCase), matching what book_from_graphql
    (novel_codex_mcp/utils.py) expects. Kept local rather than shared with
    test_write_handlers.py's identical helper, matching this test suite's
    existing one-file-per-handler-module convention."""
    book = {
        "id": "1",
        "projectId": "1",
        "seriesId": None,
        "seriesNumber": None,
        "seriesTitle": None,
        "title": "Book",
        "synopsis": None,
        "dedication": None,
        "coverImage": None,
        "coverImageThumbnail": None,
        "coverX": 50.0,
        "coverY": 50.0,
        "coverZoom": 1.0,
        "wordCount": 0,
        "asin": None,
        "isbn": None,
        "goodreadsId": None,
        "publishedDate": None,
        "publishToWeb": False,
        "ageRating": None,
        "genres": None,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    book.update(overrides)
    return book


def test_check_chapter_spelling_calls_spelling_check_endpoint():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append(endpoint)
        return {"chapter_id": 9, "american_spellings_count": 3}

    with patch.object(simple, "api_call", side_effect=fake_api_call):
        result = _run(simple.handle_simple_tool("check_chapter_spelling", {"chapter_id": 9}))

    assert calls == ["/chapters/9/spelling-check"]  # nosec
    assert result["american_spellings_count"] == 3  # nosec


def test_check_lore_document_spelling_calls_spelling_check_endpoint():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append(endpoint)
        return {"document_id": 4, "american_spellings_count": 0}

    with patch.object(simple, "api_call", side_effect=fake_api_call):
        result = _run(simple.handle_simple_tool("check_lore_document_spelling", {"document_id": 4}))

    assert calls == ["/lore-documents/4/spelling-check"]  # nosec
    assert result["american_spellings_count"] == 0  # nosec


def test_check_character_spelling_calls_spelling_check_endpoint():
    calls = []

    async def fake_api_call(endpoint, params=None, method="GET", timeout=10.0):
        calls.append(endpoint)
        return {"character_id": 7, "american_spellings_count": 1}

    with patch.object(simple, "api_call", side_effect=fake_api_call):
        result = _run(simple.handle_simple_tool("check_character_spelling", {"character_id": 7}))

    assert calls == ["/characters/7/spelling-check"]  # nosec
    assert result["american_spellings_count"] == 1  # nosec


def test_get_book_characters_uses_book_scoped_query():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "bookCharacters": [
                {
                    "id": "1",
                    "bookId": "32",
                    "characterId": "5",
                    "role": "protagonist",
                    "notes": None,
                    "createdAt": "2026-07-09T09:00:00",
                }
            ]
        }

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_book_characters", {"book_id": 32}))

    assert calls[0][1] == {"bookId": 32}  # nosec
    assert result[0]["book_id"] == 32  # nosec
    assert result[0]["role"] == "protagonist"  # nosec


def test_get_chapter_characters_filters_by_chapter_id():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "chapterCharacters": [
                {
                    "id": "1",
                    "chapterId": "9",
                    "characterId": "5",
                    "notes": None,
                    "createdAt": "2026-07-09T09:00:00",
                }
            ]
        }

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_chapter_characters", {"chapter_id": 9}))

    assert calls[0][1] == {"chapterId": 9}  # nosec
    assert result[0]["chapter_id"] == 9  # nosec


def test_unknown_tool_returns_error():
    result = _run(simple.handle_simple_tool("not_a_real_tool", {}))
    assert "Unknown tool" in result["error"]  # nosec


def test_list_projects_uses_graphql():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "projects": [
                {"id": "1", "title": "Novel One", "description": "d", "createdAt": "2026-01-01"}
            ]
        }

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("list_projects", {}))

    assert "ListProjects" in calls[0][0]  # nosec
    assert result[0]["id"] == 1  # nosec
    assert result[0]["title"] == "Novel One"  # nosec


def test_list_books_passes_project_id_and_limit():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {"books": [_graphql_book(id="9", projectId="2", title="Book Nine")]}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("list_books", {"project_id": 2}))

    assert calls[0][1] == {"limit": 50, "projectId": 2}  # nosec
    assert result[0]["id"] == 9  # nosec
    assert result[0]["project_id"] == 2  # nosec


def test_get_book_details_not_found():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"book": None}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_book_details", {"book_id": 999}))

    assert "not found" in result["error"]  # nosec


def test_get_book_details_maps_graphql_response():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert variables == {"id": 32}  # nosec
        return {"book": _graphql_book(id="32", title="Found Book", wordCount=1200)}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_book_details", {"book_id": 32}))

    assert result["id"] == 32  # nosec
    assert result["title"] == "Found Book"  # nosec
    assert result["word_count"] == 1200  # nosec


def _graphql_chapter(**overrides):
    """A full GraphQL Chapter shape (camelCase), matching what
    chapter_from_graphql (novel_codex_mcp/utils.py) expects."""
    chapter = {
        "id": "1",
        "bookId": "5",
        "sequence": 1,
        "title": "Chapter",
        "content": None,
        "contentPreview": None,
        "wordCount": 0,
        "createdAt": "2026-07-09T09:00:00",
        "updatedAt": "2026-07-09T09:00:00",
    }
    chapter.update(overrides)
    return chapter


def test_list_chapters_passes_book_id_and_limit():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {"chapters": [_graphql_chapter(id="9", bookId="33", title="Chapter Nine")]}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("list_chapters", {"book_id": 33}))

    assert calls[0][1] == {"limit": 50, "bookId": 33}  # nosec
    assert result[0]["id"] == 9  # nosec
    assert result[0]["book_id"] == 33  # nosec
    assert "content_preview" in result[0]  # nosec
    assert "content" not in result[0]  # nosec


def test_get_chapter_content_not_found():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"chapter": None}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_chapter_content", {"chapter_id": 999}))

    assert "not found" in result["error"]  # nosec


def test_get_chapter_content_includes_content_by_default():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        assert variables == {"id": 12}  # nosec
        return {"chapter": _graphql_chapter(id="12", content="Full text here")}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(simple.handle_simple_tool("get_chapter_content", {"chapter_id": 12}))

    assert result["content"] == "Full text here"  # nosec


def test_get_chapter_content_excludes_content_when_requested():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {"chapter": _graphql_chapter(id="12", content="Full text here")}

    with patch.object(simple, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            simple.handle_simple_tool(
                "get_chapter_content", {"chapter_id": 12, "include_content": False}
            )
        )

    assert result["content"] is None  # nosec
