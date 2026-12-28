"""Search handlers for the FTS, semantic, and hybrid search endpoints.

Each tool calls /<engine>-search/<scope>. The engines differ only in their
default k, which filters they forward, and their timeout. Semantic and
hybrid embed the query, so they get a longer timeout.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from ..utils import api_call

SearchHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any] | list[Any]]]


def _search_handler(
    engine: str,
    scope: str,
    default_k: int,
    filters: tuple[str, ...],
    timeout: float = 10,
) -> SearchHandler:
    async def handle(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
        params: dict[str, Any] = {
            "q": arguments["query"],
            "k": int(arguments.get("k", default_k)),
        }
        for key in filters:
            if key in arguments:
                params[key] = arguments[key]
        return await api_call(f"/search/{engine}/{scope}", params=params, timeout=timeout)

    return handle


handle_fts_search_chapters = _search_handler("fts", "chapters", 10, ("book_id", "project_id"))
handle_fts_search_lore = _search_handler("fts", "lore", 10, ("project_id", "folder_id"))
handle_fts_search_characters = _search_handler("fts", "characters", 10, ("project_id",))

handle_semantic_search_chapters = _search_handler(
    "semantic", "chapters", 5, ("book_id", "project_id"), timeout=30
)
handle_semantic_search_lore = _search_handler("semantic", "lore", 5, ("project_id",), timeout=30)
handle_semantic_search_characters = _search_handler(
    "semantic", "characters", 5, ("project_id",), timeout=30
)

handle_hybrid_search_chapters = _search_handler(
    "hybrid", "chapters", 10, ("book_id", "project_id"), timeout=30
)
handle_hybrid_search_lore = _search_handler(
    "hybrid", "lore", 10, ("project_id", "folder_id"), timeout=30
)
handle_hybrid_search_characters = _search_handler(
    "hybrid", "characters", 10, ("project_id",), timeout=30
)
