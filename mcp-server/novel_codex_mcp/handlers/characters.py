"""Character-related handlers for Novel Codex MCP Server."""

from typing import Any, cast

from ..utils import (
    add_pagination_metadata,
    api_call,
    character_from_graphql,
    filter_fields,
    graphql_call,
)

# Project + Series + Book + Character (Phase 7 -- see
# archive/graphql-poc-proposal.md "Phase 7: Character").
# americanSpellingsCount deliberately not selected here -- matches REST
# exactly: neither read_characters (list) nor read_character (single GET)
# ever compute it (only create/update/convert-spelling do), and it costs
# a real LanguageTool HTTP call per character, so selecting it in a list
# query would silently make every search_characters call N times slower
# for no REST-parity reason.
_CHARACTER_FIELDS_GQL = (
    "id projectId name aliases description skipInCharacterFinder isFavourite "
    "portraitImage portraitX portraitY portraitZoom createdAt updatedAt"
)

_LIST_CHARACTERS_QUERY = f"""
query ListCharacters($projectId: ID, $skip: Int, $limit: Int) {{
  characters(projectId: $projectId, skip: $skip, limit: $limit) {{ {_CHARACTER_FIELDS_GQL} }}
}}
"""

_GET_CHARACTER_QUERY = f"""
query GetCharacter($id: ID!) {{
  character(id: $id) {{ {_CHARACTER_FIELDS_GQL} bookIds }}
}}
"""


async def handle_search_characters(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_characters tool call."""
    project_id = arguments.get("project_id")
    skip = arguments.get("skip", 0)
    limit = arguments.get("limit", 20)
    response = await graphql_call(
        _LIST_CHARACTERS_QUERY, {"projectId": project_id, "skip": skip, "limit": limit}
    )
    if "error" in response:
        return response
    result: dict[str, Any] | list[Any] = [
        character_from_graphql(character) for character in response["characters"]
    ]

    # Apply optimizations
    if isinstance(result, list):
        # Apply field filtering
        fields = arguments.get("fields")
        summary_only = arguments.get("summary_only", True)

        if fields:
            result = filter_fields(result, fields)
        elif summary_only:
            result = filter_fields(result, ["id", "name", "project_id"])

        # Type narrowing: filter_fields preserves list type when given a list
        result = cast(list[Any], result)
        # Add pagination metadata
        result = add_pagination_metadata(result, skip, limit)

    return result


async def handle_get_character_details(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle get_character_details tool call."""
    character_id = arguments["character_id"]
    response = await graphql_call(_GET_CHARACTER_QUERY, {"id": character_id})
    if "error" in response:
        return response
    character = response.get("character")
    if character is None:
        return {"error": f"Character {character_id} not found"}
    result: dict[str, Any] = character_from_graphql(character)
    result["books"] = [int(book_id) for book_id in character["bookIds"]]

    # Apply field filtering if requested
    fields = arguments.get("fields")
    if fields:
        result = cast(dict[str, Any], filter_fields(result, fields))

    return result


async def handle_check_pronoun_usage(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle check_pronoun_usage tool call."""
    params = {
        "character_name": arguments["character_name"],
        "expected_pronouns": arguments["expected_pronouns"],
    }

    if "project_id" in arguments:
        params["project_id"] = arguments["project_id"]
    if "book_id" in arguments:
        params["book_id"] = arguments["book_id"]
    if "limit" in arguments:
        params["limit"] = arguments["limit"]

    return await api_call("/chapters/pronoun-check", params=params)
