"""Per-request Server-Timing instrumentation for dev.

Wired as top-level middleware in api/main.py, so it covers REST and GraphQL
alike and shows up in the browser's Network tab.

Per-request timing uses a ContextVar, so one request's query time stays isolated from concurrent work. The ContextVar stays scoped correctly across the await points and worker threads a single request touches (FastAPI's threadpool for sync REST handlers, Ariadne's sync GraphQL resolvers). A global would not.
"""

import time
from contextvars import ContextVar

from database import engine
from sqlalchemy import event

_query_durations: ContextVar[list[float] | None] = ContextVar("_query_durations", default=None)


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
    conn.info.setdefault("_query_start_stack", []).append(time.perf_counter())


@event.listens_for(engine, "after_cursor_execute")
def _record_query_end(conn, _cursor, _statement, _parameters, _context, _executemany):  # type: ignore[misc]
    start = conn.info["_query_start_stack"].pop()
    durations = _query_durations.get()
    if durations is not None:
        durations.append(time.perf_counter() - start)
