import logging
import os

import sqlite_vec
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)

# Load database URL from environment variable, with a default for development
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./api/novel_codex.db")

# SQLite-specific configuration
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    # Allow SQLite to be used across threads (needed for FastAPI)
    connect_args["check_same_thread"] = False
    # Wait for concurrent writers (request saves vs background index tasks)
    # instead of failing immediately with "database is locked"
    connect_args["timeout"] = 15

# Create engine with connection pooling and health checks
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,  # Verify connections are alive before using them
)

# Load sqlite-vec extension on every new SQLite connection so that vec0
# virtual tables and vec_* functions are available throughout the session.
if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _load_sqlite_vec(dbapi_conn, _connection_record):  # type: ignore[misc]
        dbapi_conn.enable_load_extension(True)
        sqlite_vec.load(dbapi_conn)
        dbapi_conn.enable_load_extension(False)
        # WAL lets readers proceed while background index tasks write, and
        # NORMAL sync is the standard (durable-enough) pairing for WAL
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _vec_table_uses_old_schema(conn, table: str, old_pk: str) -> bool:
    """Return True if a vec0 table exists and its primary key is *old_pk*.

    The legacy schema used entity IDs (chapter_id, document_id, character_id)
    directly as primary keys.  The current schema uses chunk_id so that multiple
    chunks per entity can be stored.  We detect the old schema by attempting to
    SELECT the old primary key column.
    """
    try:
        conn.execute(text(f"SELECT {old_pk} FROM {table} LIMIT 0"))  # nosec B608
        return True
    except Exception:
        return False


def create_vec_tables() -> None:
    """Create or migrate sqlite-vec companion tables for semantic search.

    Schema (chunk-based, many rows per entity):
    ──────────────────────────────────────────
    chapter_chunks       id PK │ chapter_id │ chunk_index
    lore_document_chunks id PK │ document_id │ chunk_index
    character_chunks     id PK │ character_id │ chunk_index

    vec_chapters         chunk_id PK │ embedding float[768]
    vec_lore_documents   chunk_id PK │ embedding float[768]
    vec_characters       chunk_id PK │ embedding float[768]

    Migration:
    If the vec0 tables exist with the old single-entity primary key (chapter_id,
    document_id, character_id), they are dropped so the new chunk_id schema can
    be created.  The chunk mapping tables are new, so no data is lost — the
    reindex script rebuilds everything.
    """
    with engine.connect() as conn:
        # ── Migrate old single-entity vec0 tables if present ──────────────────
        migrations = [
            ("vec_chapters", "chapter_id"),
            ("vec_lore_documents", "document_id"),
            ("vec_characters", "character_id"),
        ]
        for table, old_pk in migrations:
            if _vec_table_uses_old_schema(conn, table, old_pk):
                conn.execute(text(f"DROP TABLE IF EXISTS {table}"))  # nosec B608
                logger.info("Dropped %s (old single-entity schema); reindex to rebuild", table)

        # ── Chunk mapping tables (regular SQLite) ──────────────────────────────
        conn.execute(
            text("""
                CREATE TABLE IF NOT EXISTS chapter_chunks (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    chapter_id   INTEGER NOT NULL,
                    chunk_index  INTEGER NOT NULL,
                    UNIQUE(chapter_id, chunk_index)
                )
            """)
        )
        conn.execute(
            text("""
                CREATE TABLE IF NOT EXISTS lore_document_chunks (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id  INTEGER NOT NULL,
                    chunk_index  INTEGER NOT NULL,
                    UNIQUE(document_id, chunk_index)
                )
            """)
        )
        conn.execute(
            text("""
                CREATE TABLE IF NOT EXISTS character_chunks (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    character_id INTEGER NOT NULL,
                    chunk_index  INTEGER NOT NULL,
                    UNIQUE(character_id, chunk_index)
                )
            """)
        )

        # ── vec0 virtual tables (chunk_id as primary key) ──────────────────────
        conn.execute(
            text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS vec_chapters "
                "USING vec0(chunk_id INTEGER PRIMARY KEY, embedding float[768])"
            )
        )
        conn.execute(
            text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS vec_lore_documents "
                "USING vec0(chunk_id INTEGER PRIMARY KEY, embedding float[768])"
            )
        )
        conn.execute(
            text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS vec_characters "
                "USING vec0(chunk_id INTEGER PRIMARY KEY, embedding float[768])"
            )
        )

        conn.commit()


def create_fts_tables() -> None:
    """Create FTS5 virtual tables for full-text search with BM25 ranking.

    Schema
    ──────
    fts_chapters       title, content │ chapter_id, book_id, project_id UNINDEXED
    fts_lore_documents title, content │ document_id, project_id, folder_id UNINDEXED
    fts_characters     name, aliases, description │ character_id, project_id UNINDEXED

    UNINDEXED columns are stored but excluded from the full-text index.
    They can be used for equality filtering after FTS matching.

    All tables use the ``porter unicode61`` tokenizer for stemming and
    Unicode-aware tokenisation.
    """
    with engine.connect() as conn:
        conn.execute(
            text("""
                CREATE VIRTUAL TABLE IF NOT EXISTS fts_chapters USING fts5(
                    title, content,
                    chapter_id UNINDEXED, book_id UNINDEXED, project_id UNINDEXED,
                    tokenize='porter unicode61'
                )
            """)
        )
        conn.execute(
            text("""
                CREATE VIRTUAL TABLE IF NOT EXISTS fts_lore_documents USING fts5(
                    title, content,
                    document_id UNINDEXED, project_id UNINDEXED, folder_id UNINDEXED,
                    tokenize='porter unicode61'
                )
            """)
        )
        conn.execute(
            text("""
                CREATE VIRTUAL TABLE IF NOT EXISTS fts_characters USING fts5(
                    name, aliases, description,
                    character_id UNINDEXED, project_id UNINDEXED,
                    tokenize='porter unicode61'
                )
            """)
        )
        conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
