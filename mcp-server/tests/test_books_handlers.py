"""Unit tests for the MCP book/series search handlers (GraphQL calls mocked)."""

import asyncio
from unittest.mock import patch

from novel_codex_mcp.handlers import books


def _run(coro):
    return asyncio.run(coro)


def test_search_books_by_title_maps_and_paginates():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "books": [
                {
                    "id": "5",
                    "projectId": "1",
                    "seriesId": None,
                    "seriesNumber": None,
                    "seriesTitle": None,
                    "title": "The Ridge Action",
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
            ]
        }

    with patch.object(books, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            books.handle_search_books_by_title(
                {"project_id": 1, "title_query": "ridge", "limit": 20}
            )
        )

    assert calls[0][1] == {"projectId": 1, "query": "ridge", "skip": 0, "limit": 20}  # nosec
    assert result["items"][0]["id"] == 5  # nosec
    assert result["items"][0]["title"] == "The Ridge Action"  # nosec
    assert result["pagination"]["returned"] == 1  # nosec


def test_search_books_by_title_applies_field_filter():
    async def fake_graphql_call(query, variables=None, timeout=10.0):
        return {
            "books": [
                {
                    "id": "5",
                    "projectId": "1",
                    "seriesId": None,
                    "seriesNumber": None,
                    "seriesTitle": None,
                    "title": "The Ridge Action",
                    "synopsis": "A tale",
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
            ]
        }

    with patch.object(books, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            books.handle_search_books_by_title(
                {"project_id": 1, "title_query": "ridge", "fields": ["id", "title"]}
            )
        )

    assert set(result["items"][0].keys()) == {"id", "title"}  # nosec


def test_search_series_by_title_maps_and_paginates():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "seriesList": [
                {
                    "id": "3",
                    "projectId": "1",
                    "title": "The Coronation Saga",
                    "description": None,
                    "coverImage": None,
                    "genres": None,
                    "rating": None,
                    "createdAt": "2026-07-09T09:00:00",
                }
            ]
        }

    with patch.object(books, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            books.handle_search_series_by_title({"project_id": 1, "title_query": "coronation"})
        )

    assert calls[0][1] == {"projectId": 1, "query": "coronation", "skip": 0, "limit": 20}  # nosec
    assert result["items"][0]["id"] == 3  # nosec
    assert result["items"][0]["title"] == "The Coronation Saga"  # nosec


def test_search_chapters_by_title_maps_and_paginates():
    calls = []

    async def fake_graphql_call(query, variables=None, timeout=10.0):
        calls.append((query, variables))
        return {
            "searchChaptersByTitle": [
                {
                    "id": "7",
                    "bookId": "33",
                    "sequence": 4,
                    "title": "The Ridge Chapter",
                    "contentPreview": "It began...",
                    "wordCount": 1500,
                    "createdAt": "2026-07-09T09:00:00",
                    "updatedAt": "2026-07-09T09:00:00",
                }
            ]
        }

    with patch.object(books, "graphql_call", side_effect=fake_graphql_call):
        result = _run(
            books.handle_search_chapters_by_title({"book_id": 33, "title_query": "ridge"})
        )

    assert calls[0][1] == {"query": "ridge", "skip": 0, "limit": 20, "bookId": 33}  # nosec
    assert result["items"][0]["id"] == 7  # nosec
    assert result["items"][0]["book_id"] == 33  # nosec
    assert result["items"][0]["content_preview"] == "It began..."  # nosec
