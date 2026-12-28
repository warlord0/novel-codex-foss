"""Batch operation handlers for Novel Codex MCP Server."""

from typing import Any

from ..utils import (
    api_call,
    apply_preview_mode,
    character_from_graphql,
    filter_fields,
    graphql_call,
    lore_document_from_graphql,
)

_GET_LORE_DOCUMENTS_BATCH_QUERY = """
query GetLoreDocumentsBatch($ids: [ID!]!) {
  loreDocumentsByIds(ids: $ids) {
    id projectId folderId title content position isArchived createdAt updatedAt
  }
}
"""

_GET_CHARACTERS_BATCH_QUERY = """
query GetCharactersBatch($ids: [ID!]!) {
  charactersByIds(ids: $ids) {
    id projectId name aliases description skipInCharacterFinder isFavourite
    portraitImage portraitX portraitY portraitZoom createdAt updatedAt
  }
}
"""


async def handle_get_characters_batch(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle get_characters_batch tool call.

    One batched charactersByIds query instead of N individual REST/GraphQL
    round trips -- the same N+1 fix handle_get_lore_documents_batch already
    got (Phase 4's flagship fix); this one was deferred at the time
    (archive/graphql-poc-proposal.md) and never revisited. Missing
    IDs are simply absent from the result, same "silently skip missing
    ones" behavior the REST loop had (a failed lookup there just excluded
    that item).
    """
    character_ids = arguments["character_ids"]

    response = await graphql_call(_GET_CHARACTERS_BATCH_QUERY, {"ids": character_ids})
    if "error" in response:
        return response

    results: list[dict[str, Any]] = [
        character_from_graphql(character) for character in response["charactersByIds"]
    ]

    # Apply optimizations
    if results:
        fields = arguments.get("fields")
        summary_only = arguments.get("summary_only", True)

        if fields:
            results = filter_fields(results, fields)
        elif summary_only:
            results = filter_fields(results, ["id", "name", "project_id"])

    return {"items": results, "total": len(results)}


async def handle_get_lore_documents_batch(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle get_lore_documents_batch tool call.

    Phase 4's flagship fix (archive/graphql-poc-proposal.md):
    one batched loreDocumentsByIds query instead of N individual
    /lore-documents/{id} calls. IDs that don't exist are simply absent
    from the result -- same "silently skip missing ones" behavior the
    REST version had (a 404 there just excluded that item), no special
    per-ID error handling needed to preserve it.
    """
    document_ids = arguments["document_ids"]
    include_content = arguments.get("include_content", False)
    preview_only = arguments.get("preview_only", True)

    response = await graphql_call(_GET_LORE_DOCUMENTS_BATCH_QUERY, {"ids": document_ids})
    if "error" in response:
        return response

    results: list[dict[str, Any]] = [
        lore_document_from_graphql(doc) for doc in response["loreDocumentsByIds"]
    ]

    # Apply optimizations
    if results:
        # Remove content if not requested
        if not include_content:
            results = [{k: v for k, v in doc.items() if k != "content"} for doc in results]
        elif preview_only:
            results = apply_preview_mode(results, "content", 500)

        # Apply field filtering if requested
        fields = arguments.get("fields")
        if fields:
            results = filter_fields(results, fields)

    return {"items": results, "total": len(results)}


async def handle_get_chapters_batch(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle get_chapters_batch tool call."""
    params = {
        "chapter_ids": arguments["chapter_ids"],
        "include_content": arguments.get("include_content", True),
    }

    return await api_call("/chapters/batch", params=params)
