"""Utility functions for Novel Codex MCP Server."""

import logging
import os
from typing import Any

import httpx

# Configure logging
logger = logging.getLogger(__name__)

# Where the Novel Codex API runs (the server root, e.g. http://localhost:8000) and,
# for servers that require one, the bearer token to send with every request.
API_URL = os.getenv("NOVEL_CODEX_URL", "http://localhost:8000").rstrip("/")
API_BASE = f"{API_URL}/api/v1"
# Trailing slash matters: POST /graphql (no slash) 307-redirects to
# /graphql/ (Starlette Mount behavior) -- same reasoning as the frontend's
# CONFIG.GRAPHQL_URL.
GRAPHQL_URL = f"{API_URL}/graphql/"


def _auth_headers() -> dict[str, str]:
    token = os.getenv("NOVEL_CODEX_API_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


_LOGIN_HINT = (
    " Create an API token in the web app (Account > API token) and set it as "
    "NOVEL_CODEX_API_TOKEN for this MCP server."
)


def _status_error(prefix: str, response: httpx.Response) -> str:
    hint = _LOGIN_HINT if response.status_code == 401 else ""
    return f"{prefix} {response.status_code}: {response.text}{hint}"


async def api_call(
    endpoint: str,
    params: dict[str, Any] | None = None,
    method: str = "GET",
    timeout: float = 10.0,
) -> dict[str, Any] | list[Any]:
    """Make an API call to Novel Codex with proper error handling."""
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers=_auth_headers()
        ) as client:
            url = f"{API_BASE}{endpoint}"

            if method == "GET":
                response = await client.get(url, params=params or {})
            else:
                response = await client.request(method, url, json=params or {})

            response.raise_for_status()
            return response.json()
    except httpx.TimeoutException:
        error_msg = f"API request timed out. Is the Novel Codex API running at {API_URL}?"
        logger.error(error_msg)
        return {"error": error_msg}
    except httpx.HTTPStatusError as e:
        error_msg = _status_error("API returned error", e.response)
        logger.error(error_msg)
        return {"error": error_msg}
    except httpx.ConnectError:
        error_msg = f"Could not connect to Novel Codex API at {API_URL}. Is it running? (docker compose up -d)"
        logger.error(error_msg)
        return {"error": error_msg}
    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        logger.error(error_msg)
        return {"error": error_msg}


async def graphql_call(
    query: str,
    variables: dict[str, Any] | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Make a GraphQL call to Novel Codex with proper error handling.

    Mirrors api_call's error shape ({"error": msg}) so existing callers'
    error-checking patterns don't need to change based on which transport
    a given tool happens to use.
    """
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers=_auth_headers()
        ) as client:
            response = await client.post(
                GRAPHQL_URL, json={"query": query, "variables": variables or {}}
            )
            response.raise_for_status()
            result = response.json()

            if result.get("errors"):
                error_msg = "; ".join(
                    error.get("message", "unknown error") for error in result["errors"]
                )
                logger.error(f"GraphQL errors: {error_msg}")
                return {"error": error_msg}

            return result.get("data") or {}
    except httpx.TimeoutException:
        error_msg = f"GraphQL request timed out. Is the Novel Codex API running at {API_URL}?"
        logger.error(error_msg)
        return {"error": error_msg}
    except httpx.HTTPStatusError as e:
        error_msg = _status_error("GraphQL endpoint returned error", e.response)
        logger.error(error_msg)
        return {"error": error_msg}
    except httpx.ConnectError:
        error_msg = f"Could not connect to Novel Codex API at {API_URL}. Is it running? (docker compose up -d)"
        logger.error(error_msg)
        return {"error": error_msg}
    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        logger.error(error_msg)
        return {"error": error_msg}


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part.title() for part in rest)


def _map(src: dict[str, Any], fields: tuple[tuple[str, str], ...]) -> dict[str, Any]:
    """Map a GraphQL object to REST's snake_case shape.

    Each field is (snake_name, flags). The GraphQL key is the camelCase of
    snake_name. Flag "?" reads with .get() (None when absent); "#" coerces
    the value to int when it is not None.
    """
    out: dict[str, Any] = {}
    for name, flags in fields:
        key = _camel(name)
        value = src.get(key) if "?" in flags else src[key]
        if "#" in flags and value is not None:
            value = int(value)
        out[name] = value
    return out


def lore_document_from_graphql(doc: dict[str, Any]) -> dict[str, Any]:
    return _map(
        doc,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("folder_id", "?#"),
            ("title", ""),
            ("content", "?"),
            ("position", "?"),
            ("is_archived", ""),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def lore_document_summary_from_graphql(doc: dict[str, Any]) -> dict[str, Any]:
    return _map(
        doc,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("folder_id", "?#"),
            ("title", ""),
            ("content_preview", "?"),
            ("position", "?"),
            ("is_archived", ""),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def lore_folder_from_graphql(folder: dict[str, Any]) -> dict[str, Any]:
    return _map(
        folder,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("name", ""),
            ("parent_folder_id", "?#"),
            ("position", "?"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def lore_search_result_from_graphql(result: dict[str, Any]) -> dict[str, Any]:
    return _map(
        result,
        (
            ("document_id", "#"),
            ("title", ""),
            ("folder_path", ""),
            ("full_path", ""),
            ("title_match", ""),
            ("content_snippets", ""),
            ("updated_at", ""),
        ),
    )


def project_from_graphql(project: dict[str, Any]) -> dict[str, Any]:
    return _map(
        project,
        (("id", "#"), ("title", ""), ("description", "?"), ("created_at", "")),
    )


def series_from_graphql(series: dict[str, Any]) -> dict[str, Any]:
    return _map(
        series,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("title", ""),
            ("description", "?"),
            ("cover_image", "?"),
            ("genres", "?"),
            ("rating", "?"),
            ("created_at", ""),
        ),
    )


def book_from_graphql(book: dict[str, Any]) -> dict[str, Any]:
    return _map(
        book,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("series_id", "?#"),
            ("series_number", "?"),
            ("series_title", "?"),
            ("title", ""),
            ("synopsis", "?"),
            ("dedication", "?"),
            ("cover_image", "?"),
            ("cover_image_thumbnail", "?"),
            ("cover_x", ""),
            ("cover_y", ""),
            ("cover_zoom", ""),
            ("word_count", ""),
            ("asin", "?"),
            ("isbn", "?"),
            ("goodreads_id", "?"),
            ("published_date", "?"),
            ("publish_to_web", ""),
            ("age_rating", "?"),
            ("genres", "?"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def character_from_graphql(character: dict[str, Any]) -> dict[str, Any]:
    return _map(
        character,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("name", ""),
            ("aliases", "?"),
            ("description", "?"),
            ("skip_in_character_finder", ""),
            ("is_favourite", ""),
            ("portrait_image", "?"),
            ("portrait_x", ""),
            ("portrait_y", ""),
            ("portrait_zoom", ""),
            ("american_spellings_count", "?"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def chapter_from_graphql(chapter: dict[str, Any]) -> dict[str, Any]:
    return _map(
        chapter,
        (
            ("id", "#"),
            ("book_id", "#"),
            ("sequence", ""),
            ("title", ""),
            ("content", "?"),
            ("word_count", ""),
            ("american_spellings_count", "?"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def chapter_summary_from_graphql(chapter: dict[str, Any]) -> dict[str, Any]:
    return _map(
        chapter,
        (
            ("id", "#"),
            ("book_id", "#"),
            ("sequence", ""),
            ("title", ""),
            ("content_preview", "?"),
            ("word_count", ""),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def book_character_from_graphql(link: dict[str, Any]) -> dict[str, Any]:
    return _map(
        link,
        (
            ("id", "#"),
            ("book_id", "#"),
            ("character_id", "#"),
            ("role", "?"),
            ("notes", "?"),
            ("created_at", ""),
        ),
    )


def chapter_character_from_graphql(link: dict[str, Any]) -> dict[str, Any]:
    return _map(
        link,
        (
            ("id", "#"),
            ("chapter_id", "#"),
            ("character_id", "#"),
            ("notes", "?"),
            ("created_at", ""),
        ),
    )


def name_registry_entry_from_graphql(entry: dict[str, Any]) -> dict[str, Any]:
    return _map(
        entry,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("name", ""),
            ("occurrences", ""),
            ("status", ""),
            ("matched_character_id", "?#"),
            ("matched_character_name", "?"),
            ("first_seen", "?"),
            ("ignored", ""),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def name_availability_from_graphql(result: dict[str, Any]) -> dict[str, Any]:
    return _map(
        result,
        (
            ("name", ""),
            ("status", ""),
            ("matched_to", "?"),
            ("matched_character_id", "?#"),
        ),
    )


def chapter_temporal_marker_from_graphql(marker: dict[str, Any]) -> dict[str, Any]:
    return _map(
        marker,
        (
            ("id", "#"),
            ("chapter_id", "#"),
            ("book_id", "#"),
            ("project_id", "#"),
            ("series_id", "?#"),
            ("temporal_relation", "?"),
            ("relation_type", ""),
            ("relation_target_chapter_id", "?#"),
            ("relation_target_event_id", "?#"),
            ("duration", "?"),
            ("duration_value", "?"),
            ("duration_unit", "?"),
            ("chapter_duration_value", "?"),
            ("chapter_duration_unit", "?"),
            ("precision", "?"),
            ("confidence", "?"),
            ("evidence_quote", "?"),
            ("source", ""),
            ("calculated_start_day", "?"),
            ("calculated_end_day", "?"),
            ("calculation_error", "?"),
            ("notes", "?"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def timeline_event_from_graphql(event: dict[str, Any]) -> dict[str, Any]:
    return _map(
        event,
        (
            ("id", "#"),
            ("project_id", "#"),
            ("series_id", "?#"),
            ("name", ""),
            ("description", "?"),
            ("calculated_day", "?"),
            ("is_anchor", ""),
            ("source_chapter_id", "?#"),
            ("created_at", ""),
            ("updated_at", ""),
        ),
    )


def timeline_chapter_entry_from_graphql(entry: dict[str, Any]) -> dict[str, Any]:
    return _map(
        entry,
        (
            ("chapter_id", "#"),
            ("book_id", "#"),
            ("book_title", ""),
            ("chapter_title", ""),
            ("sequence", ""),
            ("calculated_start_day", ""),
            ("calculated_end_day", "?"),
            ("relation_type", ""),
            ("precision", "?"),
            ("confidence", "?"),
            ("source", ""),
        ),
    )


def timeline_finding_from_graphql(finding: dict[str, Any]) -> dict[str, Any]:
    return _map(
        finding,
        (
            ("chapter_id", "#"),
            ("chapter_title", "?"),
            ("type", ""),
            ("message", ""),
        ),
    )


def unplaced_chapter_from_graphql(entry: dict[str, Any]) -> dict[str, Any]:
    return _map(
        entry,
        (
            ("chapter_id", "#"),
            ("book_id", "#"),
            ("book_title", ""),
            ("chapter_title", ""),
            ("sequence", ""),
            ("reason", ""),
            ("calculation_error", "?"),
        ),
    )


def truncate_content(content: str, max_length: int = 500) -> str:
    """Truncate content to specified length with ellipsis."""
    if not content or len(content) <= max_length:
        return content
    return content[:max_length] + "..."


def add_pagination_metadata(items: list[Any], skip: int, limit: int) -> dict[str, Any]:
    """Add pagination metadata to response."""
    return {
        "items": items,
        "pagination": {
            "skip": skip,
            "limit": limit,
            "returned": len(items),
            "has_more": len(items) == limit,  # Estimate based on whether we got a full page
        },
    }


def filter_fields(
    data: dict[str, Any] | list[dict[str, Any]], fields: list[str] | None
) -> dict[str, Any] | list[dict[str, Any]]:
    """Filter data to only include specified fields."""
    if not fields:
        return data

    if isinstance(data, list):
        return [{k: v for k, v in item.items() if k in fields} for item in data]
    elif isinstance(data, dict):
        return {k: v for k, v in data.items() if k in fields}
    return data


def apply_preview_mode(
    items: list[dict[str, Any]], preview_field: str = "content", max_length: int = 500
) -> list[dict[str, Any]]:
    """Apply content preview to a list of items."""
    result = []
    for item in items:
        item_copy = item.copy()
        if preview_field in item_copy and item_copy[preview_field]:
            original_length = len(item_copy[preview_field])
            item_copy[preview_field] = truncate_content(item_copy[preview_field], max_length)
            if original_length > max_length:
                item_copy["_preview_truncated"] = True
                item_copy["_original_length"] = original_length
        result.append(item_copy)
    return result
