"""Search endpoints: GET /api/v1/search/{engine}/{scope}.

engine is fts (BM25), semantic (embeddings), or hybrid (RRF of both).
scope is chapters, lore, or characters. Each pair maps to one service
function, the filters it accepts, and its default and maximum k.
"""

import inspect
from collections.abc import Callable
from typing import Annotated, Any, Literal, NamedTuple

from database import get_db  # pyright: ignore[reportImplicitRelativeImport]
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from services.embeddings import (  # pyright: ignore[reportImplicitRelativeImport]
    search_chapters,
    search_characters,
    search_lore_documents,
)
from services.fts_search import (  # pyright: ignore[reportImplicitRelativeImport]
    search_chapters_fts,
    search_characters_fts,
    search_lore_fts,
)
from services.hybrid_search import (  # pyright: ignore[reportImplicitRelativeImport]
    hybrid_search_chapters,
    hybrid_search_characters,
    hybrid_search_lore,
)
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/search", tags=["search"])


class _Search(NamedTuple):
    fn: Callable[..., Any]
    filters: tuple[str, ...]
    default_k: int
    max_k: int


_SEARCHES: dict[tuple[str, str], _Search] = {
    ("fts", "chapters"): _Search(search_chapters_fts, ("book_id", "project_id"), 10, 50),
    ("fts", "lore"): _Search(search_lore_fts, ("project_id", "folder_id"), 10, 50),
    ("fts", "characters"): _Search(search_characters_fts, ("project_id",), 10, 50),
    ("semantic", "chapters"): _Search(search_chapters, ("book_id", "project_id"), 5, 20),
    ("semantic", "lore"): _Search(search_lore_documents, ("project_id",), 5, 20),
    ("semantic", "characters"): _Search(search_characters, ("project_id",), 5, 20),
    ("hybrid", "chapters"): _Search(hybrid_search_chapters, ("book_id", "project_id"), 10, 50),
    ("hybrid", "lore"): _Search(hybrid_search_lore, ("project_id", "folder_id"), 10, 50),
    ("hybrid", "characters"): _Search(hybrid_search_characters, ("project_id",), 10, 50),
}


@router.get("/{engine}/{scope}")
async def search(
    db: Annotated[Session, Depends(get_db)],
    engine: Annotated[Literal["fts", "semantic", "hybrid"], Path(description="Search engine")],
    scope: Annotated[Literal["chapters", "lore", "characters"], Path(description="What to search")],
    q: Annotated[str, Query(description="Search query")],
    k: Annotated[
        int | None,
        Query(description="Number of results (default 5 for semantic, 10 otherwise)", ge=1, le=50),
    ] = None,
    book_id: Annotated[int | None, Query(description="Restrict to a specific book")] = None,
    project_id: Annotated[int | None, Query(description="Restrict to a specific project")] = None,
    folder_id: Annotated[int | None, Query(description="Restrict to a specific folder")] = None,
):
    """Search chapters, lore, or characters with the chosen engine.

    Results are shaped per engine (see the engine's service): FTS adds ``rank``
    and ``snippet``; semantic adds ``distance``; hybrid adds ``rrf_score``.
    Filters that a scope does not support are ignored.
    """
    spec = _SEARCHES[(engine, scope)]
    if k is None:
        k = spec.default_k
    if k > spec.max_k:
        raise HTTPException(
            status_code=422,
            detail=f"k must be at most {spec.max_k} for {engine} search",
        )
    given: dict[str, int | None] = {
        "book_id": book_id,
        "project_id": project_id,
        "folder_id": folder_id,
    }
    filters = {name: given[name] for name in spec.filters}
    if inspect.iscoroutinefunction(spec.fn):
        results = await spec.fn(q, db, k=k, **filters)
    else:
        results = await run_in_threadpool(spec.fn, q, db, k=k, **filters)
    return {"query": q, "k": k, "results": results}
