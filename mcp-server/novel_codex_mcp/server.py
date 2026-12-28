"""Novel Codex MCP Server - provides Claude Code with access to worldbuilding data."""

import asyncio
import json
import logging
from importlib.metadata import version

import jsonschema
from mcp.server import Server, ServerRequestContext
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
)

from .handlers import (
    handle_archive_lore_document,
    handle_check_name_availability,
    handle_check_pronoun_usage,
    handle_convert_chapter_spelling,
    handle_convert_character_spelling,
    handle_convert_lore_document_spelling,
    handle_create_book,
    handle_create_chapter,
    handle_create_character,
    handle_create_characters_batch,
    handle_create_lore_document,
    handle_create_lore_documents_batch,
    handle_create_lore_folder,
    handle_create_timeline_event,
    handle_delete_chapter,
    handle_delete_timeline_event,
    handle_edit_chapter_content,
    handle_edit_lore_document,
    handle_fts_search_chapters,
    handle_fts_search_characters,
    handle_fts_search_lore,
    handle_get_chapters_batch,
    handle_get_character_details,
    handle_get_characters_batch,
    handle_get_lore_document,
    handle_get_lore_documents_batch,
    handle_get_timeline,
    handle_get_timeline_conflicts,
    handle_hybrid_search_chapters,
    handle_hybrid_search_characters,
    handle_hybrid_search_lore,
    handle_recalculate_timeline,
    handle_search_books_by_title,
    handle_search_chapter_content,
    handle_search_chapters_by_title,
    handle_search_characters,
    handle_search_lore_documents,
    handle_search_name_registry,
    handle_search_series_by_title,
    handle_semantic_search_chapters,
    handle_semantic_search_characters,
    handle_semantic_search_lore,
    handle_set_chapter_temporal_marker,
    handle_simple_tool,
    handle_unarchive_lore_document,
    handle_update_book,
    handle_update_chapter_content,
    handle_update_character,
    handle_update_lore_document,
    handle_update_timeline_event,
)
from .tools import get_tools
from .utils import API_BASE

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_INPUT_SCHEMAS = {tool.name: tool.input_schema for tool in get_tools()}


async def list_tools(
    _ctx: ServerRequestContext, _params: PaginatedRequestParams | None
) -> ListToolsResult:
    """List all available tools."""
    return ListToolsResult(tools=get_tools())


# Tool handler mapping (reduces cognitive complexity)
TOOL_HANDLERS = {
    "search_characters": handle_search_characters,
    "get_character_details": handle_get_character_details,
    "search_lore_documents": handle_search_lore_documents,
    "get_lore_document": handle_get_lore_document,
    "get_characters_batch": handle_get_characters_batch,
    "get_lore_documents_batch": handle_get_lore_documents_batch,
    "search_series_by_title": handle_search_series_by_title,
    "search_books_by_title": handle_search_books_by_title,
    "search_chapters_by_title": handle_search_chapters_by_title,
    "search_chapter_content": handle_search_chapter_content,
    "check_pronoun_usage": handle_check_pronoun_usage,
    "get_chapters_batch": handle_get_chapters_batch,
    # Name registry
    "check_name_availability": handle_check_name_availability,
    "search_name_registry": handle_search_name_registry,
    # Semantic search
    "semantic_search_chapters": handle_semantic_search_chapters,
    "semantic_search_lore": handle_semantic_search_lore,
    "semantic_search_characters": handle_semantic_search_characters,
    # FTS search
    "fts_search_chapters": handle_fts_search_chapters,
    "fts_search_lore": handle_fts_search_lore,
    "fts_search_characters": handle_fts_search_characters,
    # Hybrid search
    "hybrid_search_chapters": handle_hybrid_search_chapters,
    "hybrid_search_lore": handle_hybrid_search_lore,
    "hybrid_search_characters": handle_hybrid_search_characters,
    # Write tools
    "create_book": handle_create_book,
    "update_book": handle_update_book,
    "create_chapter": handle_create_chapter,
    "update_chapter_content": handle_update_chapter_content,
    "edit_chapter_content": handle_edit_chapter_content,
    "delete_chapter": handle_delete_chapter,
    "edit_lore_document": handle_edit_lore_document,
    "convert_chapter_spelling": handle_convert_chapter_spelling,
    "create_lore_folder": handle_create_lore_folder,
    "create_lore_document": handle_create_lore_document,
    "create_lore_documents_batch": handle_create_lore_documents_batch,
    "update_lore_document": handle_update_lore_document,
    "convert_lore_document_spelling": handle_convert_lore_document_spelling,
    "archive_lore_document": handle_archive_lore_document,
    "unarchive_lore_document": handle_unarchive_lore_document,
    "create_character": handle_create_character,
    "create_characters_batch": handle_create_characters_batch,
    "update_character": handle_update_character,
    "convert_character_spelling": handle_convert_character_spelling,
    # Temporal timeline
    "set_chapter_temporal_marker": handle_set_chapter_temporal_marker,
    "create_timeline_event": handle_create_timeline_event,
    "update_timeline_event": handle_update_timeline_event,
    "delete_timeline_event": handle_delete_timeline_event,
    "get_timeline": handle_get_timeline,
    "get_timeline_conflicts": handle_get_timeline_conflicts,
    "recalculate_timeline": handle_recalculate_timeline,
}


def _text_result(text: str, *, is_error: bool = False) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=is_error)


async def call_tool(_ctx: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
    """Handle tool calls."""
    name = params.name
    arguments = params.arguments or {}

    # The SDK does not check arguments against the tool's schema, so reject bad
    # ones here, before a handler can act on them.
    schema = _INPUT_SCHEMAS.get(name)
    if schema is not None:
        try:
            jsonschema.validate(instance=arguments, schema=schema)
        except jsonschema.ValidationError as e:
            return _text_result(f"Input validation error: {e.message}", is_error=True)

    try:
        # Route to appropriate handler
        handler = TOOL_HANDLERS.get(name)
        if handler:
            result = await handler(arguments)
        else:
            # Handle simple tools (those that don't need special processing)
            result = await handle_simple_tool(name, arguments)

        # Convert result to TextContent
        if isinstance(result, dict) and "error" in result:
            logger.error(f"Tool {name} returned error: {result['error']}")

        return _text_result(json.dumps(result, indent=2))

    except Exception as e:
        logger.error(f"Error calling tool {name}: {e}", exc_info=True)
        return _text_result(json.dumps({"error": str(e)}, indent=2))


# Create MCP server
app = Server(
    "novel-codex",
    version=version("novel-codex-mcp"),
    on_list_tools=list_tools,
    on_call_tool=call_tool,
)


async def main():
    """Run the MCP server."""
    import sys

    from mcp.server.stdio import stdio_server

    # Set stdout to line-buffered mode to prevent hangs in MCP communication.
    # The reconfigure method exists in Python 3.7+ but is not in type stubs
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(line_buffering=True)

    logger.info("Starting Novel Codex MCP Server...")
    logger.info(f"Connecting to Novel Codex API at {API_BASE}")

    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def run() -> None:
    """Console-script entry point."""
    asyncio.run(main())


if __name__ == "__main__":
    run()
