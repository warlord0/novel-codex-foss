import contextvars
import logging
import os
import time
import uuid
from collections.abc import Awaitable
from contextlib import asynccontextmanager
from typing import Callable

from ariadne import load_schema_from_path, make_executable_schema
from ariadne.asgi import GraphQL
from ariadne.asgi.handlers import GraphQLHTTPHandler
from database import SessionLocal, create_fts_tables, create_vec_tables
from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

# Aliased: "series" already names the routes.series router module import
# below, and shadowing it here would silently break both.
from graphql_app.resolvers import (
    DBSessionExtension,
    book,
    chapter,
    character,
    confidence_level_enum,
    datetime_scalar,
    duration_unit_enum,
    get_context_value,
    lore_document,
    lore_folder,
    name_registry_entry,
    precision_type_enum,
    project,
    relation_type_enum,
)
from graphql_app.resolvers import mutation as graphql_mutation
from graphql_app.resolvers import query as graphql_query
from graphql_app.resolvers import series as graphql_series
from graphql_app.timing import (
    get_db_query_count,
    get_db_time,
    get_query_count,
    reset_query_count,
    start_request_timing,
)
from routes import auth as auth_routes
from routes import (
    backups,
    books,
    chapters,
    character_finder,
    characters,
    exports,
    lore_documents,
    lore_folders,
    search,
    series,
)
from services import auth as auth_service
from starlette.middleware.cors import CORSMiddleware

# Load environment variables from .env file
_ = load_dotenv()

# ENVIRONMENT is already set by compose.yml (development/production) and
# .env.example; IS_DEV gates dev-only surfaces like the /graphql playground.
IS_DEV = os.getenv("ENVIRONMENT", "development") != "production"

# request_id via a ContextVar, not a per-request-mutated global factory --
# the previous approach (installing/reverting logging.setLogRecordFactory
# inside add_request_id below) had two real bugs: any log call outside an
# active request (background asyncio tasks like resolvers.py's
# _fire_and_forget embedding calls, or app-startup logging) hit a record
# with no request_id attribute at all, and the formatter's %(request_id)s
# raised KeyError -- silently swallowed by logging's default error
# handling ("--- Logging error ---" to stderr), meaning a real
# logger.exception(...) elsewhere could vanish with no trace. Worse, the
# global-factory swap wasn't concurrency-safe either: two in-flight
# requests both mutate the same process-wide factory, so a request's
# in-progress log calls could pick up a *different* request's id, and the
# revert-to-"old factory" in one request's `finally` could stomp on
# another's. A ContextVar is per-asyncio-task (and copied into any child
# task spawned via asyncio.create_task(), so fire-and-forget background
# work correctly keeps attributing to the request that spawned it even
# after that request has returned) -- both problems disappear, and
# .get(default) means a log record always has *some* request_id, so the
# formatter can never KeyError even for genuinely request-less logging.
_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_base_log_record_factory = logging.getLogRecordFactory()


def _request_id_log_record_factory(*args: object, **kwargs: object) -> logging.LogRecord:
    record = _base_log_record_factory(*args, **kwargs)
    record.request_id = _request_id_var.get()
    return record


logging.setLogRecordFactory(_request_id_log_record_factory)

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - [%(request_id)s] - %(message)s",
)
logger = logging.getLogger(__name__)


def _first_start_notice(password: str) -> str:
    return (
        "\n"
        "================================================================\n"
        "  Novel Codex: first start\n"
        "  Log in with this password. It is shown only this once:\n"
        "\n"
        f"      {password}\n"
        "\n"
        "  Change it under Account after you log in. If you lose it:\n"
        "  python scripts/reset_password.py\n"
        "================================================================"
    )


@asynccontextmanager
async def lifespan(app: FastAPI):  # pyright: ignore[reportUnusedParameter]
    """
    Context manager for managing the lifespan of the FastAPI application.
    Creates the search tables on startup. The main schema belongs to Alembic:
    run `alembic upgrade head` first (the image entrypoint and dev start script do).
    """
    create_vec_tables()
    create_fts_tables()
    with SessionLocal() as db:
        generated_password = auth_service.ensure_owner(db)
    if generated_password:
        logger.warning(_first_start_notice(generated_password))
    yield


app = FastAPI(
    title="Novel Codex API",
    description="""
Novel Codex provides a RESTful API for managing novel writing projects, books, chapters, characters, and lore.

## Features

- **Project Management**: Organize multiple writing projects
- **Book Organization**: Manage books, series, and collections
- **Chapter Management**: Write and organize chapters with word count tracking
- **Character Database**: Track characters with aliases and descriptions
- **Character Finder**: Intelligent detection of characters in chapter content
- **Lore Management**: Hierarchical folder structure for worldbuilding notes
- **Tagging System**: Tag books, chapters, characters, and series
- **History Tracking**: Version history for chapters and characters

## Authentication

There is a single owner. On first start the server generates a password and prints it
once in its log (or uses `NOVEL_CODEX_PASSWORD`). Log in with `POST /api/v1/auth/login`
to receive a session cookie, or send an API token as `Authorization: Bearer <token>`
(create one with `POST /api/v1/auth/api-token`). Every endpoint except the login and
status routes requires one of the two.
""",
    version="0.1.0",
    contact={
        "name": "Novel Codex",
        "url": "https://github.com/warlord0/novel-codex-foss",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
    openapi_tags=[
        {
            "name": "Series",
            "description": "Manage series - collections of related books",
        },
        {
            "name": "Books",
            "description": "Manage books including metadata and cover images",
        },
        {
            "name": "Chapters",
            "description": "Manage chapters with content, word counts, and version history",
        },
        {
            "name": "Characters",
            "description": "Manage characters with descriptions, aliases, and history tracking",
        },
        {
            "name": "Character Finder",
            "description": "Intelligent character detection in chapter content",
        },
        {
            "name": "Lore Folders",
            "description": "Hierarchical folders for organizing worldbuilding notes",
        },
        {
            "name": "Lore Documents",
            "description": "Store worldbuilding notes and lore documents",
        },
        {
            "name": "Exports",
            "description": "Export books to external formats and platforms",
        },
        {
            "name": "Semantic Search",
            "description": "Vector similarity search across chapters, lore, and characters",
        },
        {
            "name": "FTS Search",
            "description": "BM25 full-text search with porter stemming across chapters, lore, and characters",
        },
        {
            "name": "Hybrid Search",
            "description": "RRF fusion of BM25 and semantic search across chapters, lore, and characters",
        },
    ],
    lifespan=lifespan,
)


# Request ID middleware for request tracking
@app.middleware("http")
async def add_request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Add unique request ID to each request for tracking and debugging."""
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    token = _request_id_var.set(request_id)

    try:
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        _request_id_var.reset(token)


if IS_DEV:
    # Server-Timing header (see api/graphql_app/timing.py) -- surfaces DB
    # time vs. app time for every request, REST and GraphQL alike, directly
    # in the browser's Network tab. Dev-only: exposes internal timing
    # breakdown, which is diagnostic noise (and a very mild info-leak) a
    # "production" deployment has no reason to carry.
    @app.middleware("http")
    async def add_server_timing(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start_request_timing()
        request_start = time.perf_counter()
        response: Response = await call_next(request)
        total_time = time.perf_counter() - request_start
        db_time = get_db_time()
        db_queries = get_db_query_count()
        app_time = max(total_time - db_time, 0.0)
        response.headers["Server-Timing"] = (
            f'db;dur={db_time * 1000:.2f};desc="{db_queries} queries", '
            f"app;dur={app_time * 1000:.2f}, "
            f"total;dur={total_time * 1000:.2f}"
        )
        return response


# Everything that reads or changes data needs a login; the frontend files stay
# public so the login page can load. Added before the CORS middleware below, so
# CORS (which answers preflight requests) runs first.
_PROTECTED_PREFIXES = ("/api/v1", "/graphql", "/uploads", "/docs", "/redoc", "/openapi.json")
_PUBLIC_PATHS = ("/api/v1/auth/login", "/api/v1/auth/status")


@app.middleware("http")
async def require_login(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    path = request.url.path
    if not path.startswith(_PROTECTED_PREFIXES):
        return await call_next(request)
    with SessionLocal() as db:
        owner = auth_service.get_owner(db)
    method = auth_service.authenticate(owner, request.headers, request.cookies)
    request.state.auth_method = method
    if method is None and path not in _PUBLIC_PATHS:
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return await call_next(request)


# Load CORS origins from environment variable
origins_str = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080",
)
origins = [origin.strip() for origin in origins_str.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Content-Type", "Authorization"],
    # Server-Timing is visible in DevTools' Network tab regardless of CORS,
    # but reading it via JS (response.headers.get, or the Resource Timing
    # API's serverTiming) needs it on the CORS-exposed allowlist for
    # cross-origin requests -- frontend (5173) and API (8000) are different
    # origins in dev.
    expose_headers=["Server-Timing"],
)


# Create a new APIRouter for /api/v1
api_v1_router = APIRouter(prefix="/api/v1")

# Include all existing routers into the api_v1_router
api_v1_router.include_router(books.router)
api_v1_router.include_router(chapters.router)
api_v1_router.include_router(characters.router)
api_v1_router.include_router(series.router)
api_v1_router.include_router(character_finder.router)
api_v1_router.include_router(lore_folders.router)
api_v1_router.include_router(lore_documents.router)
api_v1_router.include_router(search.router)
api_v1_router.include_router(exports.router)
api_v1_router.include_router(backups.router)
api_v1_router.include_router(auth_routes.router)

# Include the api_v1_router into the main app
app.include_router(api_v1_router)

# Mount static files for uploads
uploads_dir = os.path.join(os.path.dirname(os.path.realpath(__file__)), "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# GraphQL for Lore (see archive/graphql-poc-proposal.md). Was
# dev-only while it was an unfinished exploration surface; now always-on,
# same posture as REST (no auth on either), since the frontend/MCP
# migration depends on it existing wherever the frontend runs -- gating it
# behind IS_DEV would silently break Lore in the "production" deployment,
# which has no way to reach a dev-only endpoint. debug stays tied to
# IS_DEV so error responses don't leak stack traces outside dev, matching
# how REST already behaves by default.
graphql_schema_path = os.path.join(
    os.path.dirname(os.path.realpath(__file__)), "graphql_app", "schema.graphql"
)
graphql_type_defs = load_schema_from_path(graphql_schema_path)
graphql_schema = make_executable_schema(
    graphql_type_defs,
    graphql_query,
    graphql_mutation,
    lore_folder,
    lore_document,
    project,
    graphql_series,
    book,
    character,
    chapter,
    name_registry_entry,
    relation_type_enum,
    duration_unit_enum,
    precision_type_enum,
    confidence_level_enum,
    datetime_scalar,
    convert_names_case=True,
)
app.mount(
    "/graphql",
    GraphQL(
        graphql_schema,
        debug=IS_DEV,
        context_value=get_context_value,
        http_handler=GraphQLHTTPHandler(extensions=[DBSessionExtension]),
    ),
)

if IS_DEV:
    # Benchmark support only (see the proposal doc's "Benchmarking plan") --
    # a REST scalar baseline with no DB involved, and a query-count readout
    # for api/scripts/graphql_benchmark.py to compare against GraphQL. Not
    # used by the frontend/MCP, so this stays dev-only.
    @app.get("/ping")
    def rest_ping() -> str:
        return "pong"

    @app.post("/debug/query-count/reset")
    def reset_query_count_endpoint() -> dict[str, str]:
        reset_query_count()
        return {"status": "reset"}

    @app.get("/debug/query-count")
    def get_query_count_endpoint() -> dict[str, int]:
        return {"count": get_query_count()}


# Production image: the built frontend sits beside this file. Mounted last so the
# API, uploads and GraphQL routes above take precedence. The frontend routes by
# URL hash, so no SPA fallback is needed.
static_dir = os.path.join(os.path.dirname(os.path.realpath(__file__)), "static")
if os.path.isdir(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
