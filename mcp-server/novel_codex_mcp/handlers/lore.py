"""Lore-related handlers for Novel Codex MCP Server."""

from typing import Any, cast

from ..utils import (
    add_pagination_metadata,
    apply_preview_mode,
    filter_fields,
    graphql_call,
    lore_document_from_graphql,
    lore_document_summary_from_graphql,
    truncate_content,
)

# Chars, not tokens — but a safe, well-under-the-tool-result-budget ceiling so a
# single oversized document (seen: 139k chars) can't hard-fail the call outright.
_LORE_DOCUMENT_HARD_LIMIT = 20000

_SEARCH_DOCUMENTS_QUERY = """
query SearchLoreDocuments($projectId: ID!, $folderId: ID, $includeArchived: Boolean, $skip: Int, $limit: Int) {
  loreDocuments(projectId: $projectId, folderId: $folderId, includeArchived: $includeArchived, skip: $skip, limit: $limit) {
    id projectId folderId title contentPreview position isArchived createdAt updatedAt
  }
}
"""

_GET_DOCUMENT_QUERY = """
query GetLoreDocument($id: ID!) {
  loreDocument(id: $id) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""


async def handle_search_lore_documents(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_lore_documents tool call."""
    variables: dict[str, Any] = {}
    if "project_id" in arguments:
        variables["projectId"] = arguments["project_id"]
    if "folder_id" in arguments:
        variables["folderId"] = arguments["folder_id"]
    skip = arguments.get("skip", 0)
    limit = arguments.get("limit", 20)
    variables["skip"] = skip
    variables["limit"] = limit
    if arguments.get("include_archived"):
        variables["includeArchived"] = True

    response = await graphql_call(_SEARCH_DOCUMENTS_QUERY, variables)
    if "error" in response:
        return response

    result: dict[str, Any] | list[Any] = [
        lore_document_summary_from_graphql(doc) for doc in response["loreDocuments"]
    ]

    # Apply field filtering or preview mode
    fields = arguments.get("fields")
    preview_only = arguments.get("preview_only", True)

    if fields:
        result = filter_fields(result, fields)
    elif preview_only:
        result = apply_preview_mode(cast(list[dict[str, Any]], result), "content", 500)

    # Type narrowing: filter_fields/apply_preview_mode preserve list type when given a list
    result = cast(list[Any], result)
    # Add pagination metadata
    result = add_pagination_metadata(result, skip, limit)

    return result


async def handle_get_lore_document(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle get_lore_document tool call."""
    document_id = arguments["document_id"]
    include_content = arguments.get("include_content", True)
    preview_only = arguments.get("preview_only", False)
    max_length = arguments.get("max_length") or (500 if preview_only else _LORE_DOCUMENT_HARD_LIMIT)

    response = await graphql_call(_GET_DOCUMENT_QUERY, {"id": document_id})
    if "error" in response:
        return response
    if response.get("loreDocument") is None:
        return {"error": f"Lore document {document_id} not found"}

    result: dict[str, Any] = lore_document_from_graphql(response["loreDocument"])

    # Apply optimizations
    content = result.get("content")
    if not include_content and "content" in result:
        result = {k: v for k, v in result.items() if k != "content"}
    elif content and (preview_only or len(content) > max_length):
        result = {**result, "content": truncate_content(content, max_length)}
        result["_preview_truncated"] = True
        result["_original_length"] = len(content)

    # Apply field filtering if requested
    fields = arguments.get("fields")
    if fields:
        result = cast(dict[str, Any], filter_fields(result, fields))

    return result
