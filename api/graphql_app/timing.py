"""Per-request Server-Timing instrumentation for dev (see the
"Benchmarking plan" / "Results" sections of
archive/graphql-poc-proposal.md).

Applies to REST and GraphQL alike -- wired as top-level middleware in
api/main.py, not scoped to the /graphql mount, since the point is seeing
both live in the browser's Network tab, side by side, without needing to
run api/scripts/graphql_benchmark.py for every check.

Per-request timing uses a ContextVar, so one request's query time stays isolated from concurrent work. The ContextVar stays scoped correctly across the await points and worker threads a single request touches (FastAPI's threadpool for sync REST handlers, Ariadne's sync GraphQL resolvers). A global would not. The cumulative count below is a plain global on purpose: the sequential benchmark script resets it with one request and reads it back with another.
"""

import time
from contextvars import ContextVar

from database import engine
from sqlalchemy import event

_query_durations: ContextVar[list[float] | None] = ContextVar("_query_durations", default=None)

_total_queries = 0


def reset_query_count() -> None:
    global _total_queries
    _total_queries = 0


def get_query_count() -> int:
    return _total_queries


def start_request_timing() -> None:
    _query_durations.set([])


def get_db_time() -> float:
    durations = _query_durations.get()
    return sum(durations) if durations else 0.0


def get_db_query_count() -> int:
    durations = _query_durations.get()
    return len(durations) if durations else 0


@event.listens_for(engine, "before_cursor_execute")
def _record_query_start(conn, _cursor, _statement, _parameters, _context, _executemany):  # type: ignore[misc]
    global _total_queries
    _total_queries += 1
    conn.info.setdefault("_query_start_stack", []).append(time.perf_counter())


@event.listens_for(engine, "after_cursor_execute")
def _record_query_end(conn, _cursor, _statement, _parameters, _context, _executemany):  # type: ignore[misc]
    start = conn.info["_query_start_stack"].pop()
    durations = _query_durations.get()
    if durations is not None:
        durations.append(time.perf_counter() - start)
