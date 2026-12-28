"""Server wiring, exercised through the SDK's in-memory client.

The handler tests never import the server, so an incompatible mcp release once
crashed it on startup while they stayed green.
"""

import asyncio
from unittest.mock import AsyncMock

from mcp import Client
from novel_codex_mcp import server


def _call(name, arguments):
    async def run():
        async with Client(server.app) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run())


def test_server_lists_a_tool_for_every_dedicated_handler():
    async def run():
        async with Client(server.app) as client:
            return await client.list_tools()

    names = {tool.name for tool in asyncio.run(run()).tools}
    assert set(server.TOOL_HANDLERS) <= names  # nosec


def test_arguments_that_break_the_schema_never_reach_the_handler(monkeypatch):
    handler = AsyncMock()
    monkeypatch.setitem(server.TOOL_HANDLERS, "delete_chapter", handler)

    result = _call("delete_chapter", {"chapter_id": 1})

    assert result.is_error  # nosec
    assert "'title' is a required property" in result.content[0].text  # nosec
    handler.assert_not_awaited()


def test_handler_exception_is_returned_as_an_error_message(monkeypatch):
    handler = AsyncMock(side_effect=RuntimeError("boom"))
    monkeypatch.setitem(server.TOOL_HANDLERS, "get_timeline", handler)

    result = _call("get_timeline", {"project_id": 1})

    assert '"error": "boom"' in result.content[0].text  # nosec
    handler.assert_awaited_once()
