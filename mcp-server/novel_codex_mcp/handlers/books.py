"""Book/Series/Chapter-related handlers for Novel Codex MCP Server."""

from typing import Any, cast

from ..utils import (
    add_pagination_metadata,
    api_call,
    book_from_graphql,
    chapter_summary_from_graphql,
    filter_fields,
    graphql_call,
    series_from_graphql,
)

# Project + Book (Phase 6, MCP pass -- see
# archive/graphql-poc-proposal.md "Phase 6: Project + Series +
# Book"). Field lists match series_from_graphql/book_from_graphql (utils.py).
# These reuse seriesList/books' own `search` param (a project-scoped title
# ilike, identical to what dedicated searchSeriesByTitle/searchBooksByTitle
# query fields used to do) rather than a separate query field -- the
# dedicated fields were byte-for-byte duplicate resolvers, removed in the
# tool-surface audit (see archive/graphql-poc-proposal.md).
_SEARCH_SERIES_QUERY = """
query SearchSeriesByTitle($projectId: ID!, $query: String!, $skip: Int, $limit: Int) {
  seriesList(projectId: $projectId, search: $query, skip: $skip, limit: $limit) {
    id projectId title description coverImage genres rating createdAt
  }
}
"""

_SEARCH_BOOKS_QUERY = """
query SearchBooksByTitle($projectId: ID!, $query: String!, $skip: Int, $limit: Int) {
  books(projectId: $projectId, search: $query, skip: $skip, limit: $limit) {
    id projectId seriesId seriesNumber seriesTitle title synopsis dedication
    coverImage coverImageThumbnail coverX coverY coverZoom wordCount asin isbn
    goodreadsId publishedDate publishToWeb ageRating genres createdAt updatedAt
  }
}
"""

# Chapter (Phase 9, MCP pass -- see archive/graphql-poc-proposal.md
# "Phase 9: Chapter"). Field list matches chapter_summary_from_graphql
# (utils.py) -- content_preview, not full content, same as REST's
# search_chapters_by_title (which uses ChapterListResponse).
_SEARCH_CHAPTERS_QUERY = """
query SearchChaptersByTitle($query: String!, $projectId: ID, $bookId: ID, $skip: Int, $limit: Int) {
  searchChaptersByTitle(query: $query, projectId: $projectId, bookId: $bookId, skip: $skip, limit: $limit) {
    id bookId sequence title contentPreview wordCount createdAt updatedAt
  }
}
"""


async def handle_search_series_by_title(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_series_by_title tool call."""
    project_id = arguments["project_id"]
    title_query = arguments["title_query"]
    skip = arguments.get("skip", 0)
    limit = arguments.get("limit", 20)

    response = await graphql_call(
        _SEARCH_SERIES_QUERY,
        {"projectId": project_id, "query": title_query, "skip": skip, "limit": limit},
    )
    if "error" in response:
        return response
    result: dict[str, Any] | list[Any] = [
        series_from_graphql(series) for series in response["seriesList"]
    ]

    if isinstance(result, list):
        fields = arguments.get("fields")
        if fields:
            result = filter_fields(result, fields)
            # Type narrowing: filter_fields preserves list type when given a list
            result = cast(list[Any], result)
        result = add_pagination_metadata(result, skip, limit)
    return result


async def handle_search_books_by_title(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_books_by_title tool call."""
    project_id = arguments["project_id"]
    title_query = arguments["title_query"]
    skip = arguments.get("skip", 0)
    limit = arguments.get("limit", 20)

    response = await graphql_call(
        _SEARCH_BOOKS_QUERY,
        {"projectId": project_id, "query": title_query, "skip": skip, "limit": limit},
    )
    if "error" in response:
        return response
    result: dict[str, Any] | list[Any] = [book_from_graphql(book) for book in response["books"]]

    if isinstance(result, list):
        fields = arguments.get("fields")
        if fields:
            result = filter_fields(result, fields)
            # Type narrowing: filter_fields preserves list type when given a list
            result = cast(list[Any], result)
        result = add_pagination_metadata(result, skip, limit)
    return result


async def handle_search_chapters_by_title(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_chapters_by_title tool call."""
    project_id = arguments.get("project_id")
    book_id = arguments.get("book_id")
    title_query = arguments["title_query"]
    skip = arguments.get("skip", 0)
    limit = arguments.get("limit", 20)

    variables: dict[str, Any] = {"query": title_query, "skip": skip, "limit": limit}
    if project_id:
        variables["projectId"] = project_id
    if book_id:
        variables["bookId"] = book_id

    response = await graphql_call(_SEARCH_CHAPTERS_QUERY, variables)
    if "error" in response:
        return response
    result: dict[str, Any] | list[Any] = [
        chapter_summary_from_graphql(chapter) for chapter in response["searchChaptersByTitle"]
    ]

    if isinstance(result, list):
        fields = arguments.get("fields")
        if fields:
            result = filter_fields(result, fields)
            # Type narrowing: filter_fields preserves list type when given a list
            result = cast(list[Any], result)
        result = add_pagination_metadata(result, skip, limit)
    return result


async def handle_search_chapter_content(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_chapter_content tool call."""
    query = arguments["query"]
    params = {"query": query}

    if "project_id" in arguments:
        params["project_id"] = arguments["project_id"]
    if "book_id" in arguments:
        params["book_id"] = arguments["book_id"]
    if "use_regex" in arguments:
        params["use_regex"] = arguments["use_regex"]
    if "return_lines" in arguments:
        params["return_lines"] = arguments["return_lines"]
    if "context_chars" in arguments:
        params["context_chars"] = arguments["context_chars"]
    if "limit" in arguments:
        params["limit"] = arguments["limit"]

    return await api_call("/chapters/search-content", params=params)
