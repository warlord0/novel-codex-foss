"""Embedding service: Ollama client, sqlite-vec storage, and semantic search helpers.

Chunking model
──────────────
Each piece of content (chapter, lore document, character description) is split
into overlapping 500-word chunks before embedding.  Every chunk produces one row
in the corresponding chunk mapping table (chapter_chunks / lore_document_chunks /
character_chunks) and one vector row in the vec0 virtual table (vec_chapters /
vec_lore_documents / vec_characters).

This means the relationship is 1 entity → N vectors, not 1:1.

Chunk size (500 words, ~650 tokens) is well inside nomic-embed-text's 2,048
BERT-token context window even for punctuation-heavy fiction and Markdown lore
documents.  100-word overlap preserves context across chunk boundaries.

Background task functions (embed_*) create their own database sessions because
the session injected into a route is closed when the response is sent — before
background tasks run.

Semantic search functions (search_*) accept a live session because they are
called from within a request/response cycle.
"""

from __future__ import annotations

import logging
import os
import re
import struct
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
EMBEDDING_DIM = 768  # nomic-embed-text output dimension

CHUNK_SIZE = 500  # words per chunk
CHUNK_OVERLAP = 100  # words shared between adjacent chunks


# ── Text normalisation ─────────────────────────────────────────────────────────

# Typographic Unicode → ASCII replacements that reduce BERT token inflation.
_UNICODE_NORMALIZE: list[tuple[str, str]] = [
    ("“", '"'),  # left double quotation mark  "
    ("”", '"'),  # right double quotation mark "
    ("‘", "'"),  # left single quotation mark  '
    ("’", "'"),  # right single quotation mark / apostrophe '
    ("–", "-"),  # en dash  –
    ("—", "-"),  # em dash  —
    ("…", "..."),  # horizontal ellipsis  …
    (" ", " "),  # non-breaking space
]


def _strip_markdown(text: str) -> str:
    """Remove Markdown formatting tokens to reduce BERT token inflation.

    Lore documents and character profiles are stored as Markdown.  BERT
    tokenises each ``#``, ``*``, ``-``, ``|``, ``:`` as a separate token,
    inflating the count 3–4× for structured documents vs plain prose.  Stripping
    formatting reduces token density to that of normal text.
    """
    # Code fences (remove entirely to avoid noise)
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"`[^`]+`", " ", text)
    # Horizontal rules
    text = re.sub(r"^[-*_]{3,}\s*$", " ", text, flags=re.MULTILINE)
    # ATX headers: strip leading #+ but keep the header text
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    # Bold / italic / strikethrough markers
    text = re.sub(r"\*{1,3}|_{1,3}|~{1,2}", " ", text)
    # Blockquote markers
    text = re.sub(r"^\s*>\s*", "", text, flags=re.MULTILINE)
    # Ordered + unordered list markers
    text = re.sub(r"^\s*[-*+]\s+", " ", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+\.\s+", " ", text, flags=re.MULTILINE)
    # Table pipes and alignment rows
    text = re.sub(r"\|", " ", text)
    text = re.sub(r"^[\s:-]+$", " ", text, flags=re.MULTILINE)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_text(text: str) -> str:
    """Strip Markdown formatting and normalise typographic Unicode.

    Does NOT truncate — call :func:`_chunk_text` afterwards to split into
    BERT-safe pieces.
    """
    text = _strip_markdown(text)
    for src, dst in _UNICODE_NORMALIZE:
        if src in text:
            text = text.replace(src, dst)
    return text


def _chunk_text(
    text: str,
    size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Split normalised text into overlapping word chunks.

    Each chunk is at most *size* words.  Adjacent chunks share *overlap* words
    so that sentences spanning a boundary appear in both.  A single chunk is
    returned for texts shorter than *size* words.

    Example with size=500, overlap=100:
        chunk 0: words   0–499
        chunk 1: words 400–899  (100-word overlap with chunk 0)
        chunk 2: words 800–1299
        …
    """
    words = text.split()
    if not words:
        return []
    if len(words) <= size:
        return [text]

    step = size - overlap
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += step
    return chunks


# ── Serialisation ──────────────────────────────────────────────────────────────


def _normalize(vector: list[float]) -> list[float]:
    """Return a unit-length copy of vector (L2 normalisation).

    Normalising before storage means sqlite-vec's L2 distance equals cosine
    distance — both range 0–2, where 0 is identical and 2 is opposite.
    Without this, L2 distance is dominated by vector magnitude, not direction.
    """
    import math

    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0.0:
        return vector
    return [x / norm for x in vector]


def _serialize(vector: list[float]) -> bytes:
    """Pack a Python float list into raw float32 bytes for sqlite-vec storage."""
    return struct.pack(f"{len(vector)}f", *vector)


# ── Ollama client ──────────────────────────────────────────────────────────────


async def _get_embedding(text: str) -> list[float] | None:
    """Call the Ollama embeddings endpoint and return the vector, or None on error.

    Callers are responsible for ensuring *text* fits within the model context
    window.  Use :func:`_chunk_text` to pre-split large content.

    An empty OLLAMA_BASE_URL means semantic search is switched off.
    """
    if not OLLAMA_BASE_URL:
        return None
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/embeddings",
                json={"model": OLLAMA_EMBED_MODEL, "prompt": text},
            )
            response.raise_for_status()
            return response.json()["embedding"]
    except Exception:
        logger.exception("Ollama embedding request failed (base_url=%s)", OLLAMA_BASE_URL)
        return None


# ── Core chunk upsert / delete helpers ────────────────────────────────────────


async def _upsert_chunks(
    db: "Session",
    chunk_table: str,
    vec_table: str,
    entity_col: str,
    entity_id: int,
    text: str,
) -> tuple[int, int]:
    """Normalise, chunk, embed, and store vectors for one entity.

    Deletes any existing chunks for *entity_id* first (idempotent).

    Returns ``(chunks_indexed, errors)`` where *errors* counts chunks whose
    Ollama call failed.
    """
    from sqlalchemy import text as sql

    normalized = _normalize_text(text)
    chunks = _chunk_text(normalized)
    if not chunks:
        return 0, 0

    # Phase 1: embed every chunk BEFORE touching the database. Ollama calls
    # can take seconds (cold model load, large chapters); holding a write
    # transaction across them locks out every other writer — including the
    # editor's saves — for the duration.
    vectors: list[tuple[int, bytes]] = []
    errors = 0
    for chunk_idx, chunk_content in enumerate(chunks):
        vector = await _get_embedding(chunk_content)
        if vector is None:
            errors += 1
            continue
        vectors.append((chunk_idx, _serialize(_normalize(vector))))

    # Phase 2: one short write transaction — replace stale vectors atomically
    existing = db.execute(
        sql(f"SELECT id FROM {chunk_table} WHERE {entity_col} = :eid"),  # nosec B608
        {"eid": entity_id},
    ).fetchall()
    for (cid,) in existing:
        db.execute(
            sql(f"DELETE FROM {vec_table} WHERE chunk_id = :cid"),  # nosec B608
            {"cid": cid},
        )
    db.execute(
        sql(f"DELETE FROM {chunk_table} WHERE {entity_col} = :eid"),  # nosec B608
        {"eid": entity_id},
    )

    indexed = 0
    for chunk_idx, embedding in vectors:
        result = db.execute(
            sql(
                f"INSERT INTO {chunk_table}({entity_col}, chunk_index) VALUES (:eid, :cidx)"  # nosec B608
            ),
            {"eid": entity_id, "cidx": chunk_idx},
        )
        chunk_id = result.lastrowid
        db.execute(
            sql(f"INSERT INTO {vec_table}(chunk_id, embedding) VALUES (:cid, :emb)"),  # nosec B608
            {"cid": chunk_id, "emb": embedding},
        )
        indexed += 1

    db.commit()
    return indexed, errors


def _delete_chunks(
    db: "Session",
    chunk_table: str,
    vec_table: str,
    entity_col: str,
    entity_id: int,
) -> None:
    """Delete all chunk vectors for *entity_id* from both mapping and vec tables."""
    from sqlalchemy import text as sql

    existing = db.execute(
        sql(f"SELECT id FROM {chunk_table} WHERE {entity_col} = :eid"),  # nosec B608
        {"eid": entity_id},
    ).fetchall()
    for (cid,) in existing:
        db.execute(
            sql(f"DELETE FROM {vec_table} WHERE chunk_id = :cid"),  # nosec B608
            {"cid": cid},
        )
    db.execute(
        sql(f"DELETE FROM {chunk_table} WHERE {entity_col} = :eid"),  # nosec B608
        {"eid": entity_id},
    )
    db.commit()


# ── Background embed tasks (each owns its session) ────────────────────────────


async def embed_chapter(chapter_id: int, content: str) -> None:
    """Generate and store chapter embedding chunks. Designed for use as a background task."""
    if not content or not content.strip():
        return

    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        ok, err = await _upsert_chunks(
            db, "chapter_chunks", "vec_chapters", "chapter_id", chapter_id, content
        )
        logger.info("Embedded chapter %d (%d chunks, %d errors)", chapter_id, ok, err)
    finally:
        db.close()


async def delete_chapter_embedding(chapter_id: int) -> None:
    """Remove all embedding chunks for a chapter when the chapter is deleted."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        _delete_chunks(db, "chapter_chunks", "vec_chapters", "chapter_id", chapter_id)
    finally:
        db.close()


async def embed_lore_document(document_id: int, content: str) -> None:
    """Generate and store lore document embedding chunks."""
    if not content or not content.strip():
        return

    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        ok, err = await _upsert_chunks(
            db,
            "lore_document_chunks",
            "vec_lore_documents",
            "document_id",
            document_id,
            content,
        )
        logger.info("Embedded lore document %d (%d chunks, %d errors)", document_id, ok, err)
    finally:
        db.close()


async def delete_lore_document_embedding(document_id: int) -> None:
    """Remove all embedding chunks for a lore document when it is deleted."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        _delete_chunks(
            db,
            "lore_document_chunks",
            "vec_lore_documents",
            "document_id",
            document_id,
        )
    finally:
        db.close()


async def embed_character(character_id: int, description: str) -> None:
    """Generate and store character description embedding chunks."""
    if not description or not description.strip():
        return

    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        ok, err = await _upsert_chunks(
            db,
            "character_chunks",
            "vec_characters",
            "character_id",
            character_id,
            description,
        )
        logger.info("Embedded character %d (%d chunks, %d errors)", character_id, ok, err)
    finally:
        db.close()


async def delete_character_embedding(character_id: int) -> None:
    """Remove all embedding chunks for a character when it is deleted."""
    from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]

    db = SessionLocal()
    try:
        _delete_chunks(
            db,
            "character_chunks",
            "vec_characters",
            "character_id",
            character_id,
        )
    finally:
        db.close()


# ── Semantic search (called within a request) ──────────────────────────────────


def _resolve_chunks(
    db: "Session",
    chunk_table: str,
    entity_col: str,
    chunk_ids: list[int],
    chunk_to_dist: dict[int, float],
    k: int,
) -> list[tuple[int, float]]:
    """Map chunk IDs → entity IDs and return the top-k unique entities.

    When multiple chunks from the same entity appear in the results the chunk
    with the *lowest* (best) distance is used to represent that entity.
    Returns a list of ``(entity_id, distance)`` pairs sorted by distance.
    """
    from sqlalchemy import text as sql

    if not chunk_ids:
        return []

    placeholders = ",".join(str(cid) for cid in chunk_ids)
    mapping = db.execute(
        sql(
            f"SELECT id, {entity_col} FROM {chunk_table} WHERE id IN ({placeholders})"  # nosec B608
        )
    ).fetchall()

    entity_to_dist: dict[int, float] = {}
    for chunk_id, entity_id in mapping:
        dist = chunk_to_dist.get(chunk_id, float("inf"))
        if entity_id not in entity_to_dist or dist < entity_to_dist[entity_id]:
            entity_to_dist[entity_id] = dist

    return sorted(entity_to_dist.items(), key=lambda x: x[1])[:k]


async def search_chapters(
    query: str,
    db: "Session",
    k: int = 5,
    book_id: int | None = None,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    """Return up to k chapters most semantically similar to the query string.

    Searches across all chunks of every chapter; if multiple chunks from the
    same chapter match, the chunk with the lowest distance wins.

    Pass *book_id* or *project_id* to restrict results to a single book or
    project.  sqlite-vec KNN does not support inline WHERE filtering on other
    columns, so candidates are over-fetched from the vector index and then
    post-filtered in Python before the top-k are returned.
    """
    from sqlalchemy import text as sql

    vector = await _get_embedding(query)
    if vector is None:
        return []

    filtering = book_id is not None or project_id is not None
    # When filtering by book/project, always scan the full 500-chunk budget so
    # that the best-matching chapter in the filtered set is never dropped by
    # the over-fetch cap before the Python-side filter runs.
    fetch_k = 500 if filtering else min(k * 4, 100)

    vec_rows = db.execute(
        sql(
            "SELECT chunk_id, distance FROM vec_chapters "
            "WHERE embedding MATCH :q AND k = :k "
            "ORDER BY distance"
        ),
        {"q": _serialize(_normalize(vector)), "k": fetch_k},
    ).fetchall()

    if not vec_rows:
        return []

    chunk_to_dist = {r[0]: r[1] for r in vec_rows}
    # When filtering we need more candidate entities than k before the filter
    candidate_limit = fetch_k if filtering else k
    top_chapters = _resolve_chunks(
        db,
        "chapter_chunks",
        "chapter_id",
        list(chunk_to_dist),
        chunk_to_dist,
        candidate_limit,
    )

    if not top_chapters:
        return []

    from models import Book, Chapter  # pyright: ignore[reportImplicitRelativeImport]

    chapter_ids = [cid for cid, _ in top_chapters]
    chapter_query = db.query(Chapter).filter(Chapter.id.in_(chapter_ids))

    if book_id is not None:
        chapter_query = chapter_query.filter(Chapter.book_id == book_id)
    elif project_id is not None:
        chapter_query = chapter_query.join(Book).filter(Book.project_id == project_id)

    chapters = chapter_query.all()
    chapter_map = {ch.id: ch for ch in chapters}

    results: list[dict[str, object]] = []
    for chapter_id, distance in top_chapters:
        ch = chapter_map.get(chapter_id)
        if ch:
            results.append(
                {
                    "chapter_id": ch.id,
                    "book_id": ch.book_id,
                    "sequence": ch.sequence,
                    "title": ch.title,
                    "content_preview": ch.content[:300] if ch.content else None,
                    "word_count": ch.word_count,
                    "distance": distance,
                }
            )
            if len(results) == k:
                break
    return results


async def search_lore_documents(
    query: str,
    db: "Session",
    k: int = 5,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    """Return up to k lore documents most semantically similar to the query string.

    Pass *project_id* to restrict results to one project.
    """
    from sqlalchemy import text as sql

    vector = await _get_embedding(query)
    if vector is None:
        return []

    filtering = project_id is not None
    fetch_k = 500 if filtering else min(k * 4, 100)

    vec_rows = db.execute(
        sql(
            "SELECT chunk_id, distance FROM vec_lore_documents "
            "WHERE embedding MATCH :q AND k = :k "
            "ORDER BY distance"
        ),
        {"q": _serialize(_normalize(vector)), "k": fetch_k},
    ).fetchall()

    if not vec_rows:
        return []

    chunk_to_dist = {r[0]: r[1] for r in vec_rows}
    candidate_limit = fetch_k if filtering else k
    top_docs = _resolve_chunks(
        db,
        "lore_document_chunks",
        "document_id",
        list(chunk_to_dist),
        chunk_to_dist,
        candidate_limit,
    )

    if not top_docs:
        return []

    from models import LoreDocument  # pyright: ignore[reportImplicitRelativeImport]

    doc_ids = [did for did, _ in top_docs]
    doc_query = db.query(LoreDocument).filter(LoreDocument.id.in_(doc_ids))

    if project_id is not None:
        doc_query = doc_query.filter(LoreDocument.project_id == project_id)

    documents = doc_query.all()
    doc_map = {d.id: d for d in documents}

    results: list[dict[str, object]] = []
    for doc_id, distance in top_docs:
        doc = doc_map.get(doc_id)
        if doc:
            results.append(
                {
                    "document_id": doc.id,
                    "project_id": doc.project_id,
                    "folder_id": doc.folder_id,
                    "title": doc.title,
                    "content_preview": doc.content[:400] if doc.content else None,
                    "distance": distance,
                }
            )
            if len(results) == k:
                break
    return results


async def search_characters(
    query: str,
    db: "Session",
    k: int = 5,
    project_id: int | None = None,
) -> list[dict[str, object]]:
    """Return up to k characters most semantically similar to the query string.

    Pass *project_id* to restrict results to one project.
    """
    from sqlalchemy import text as sql

    vector = await _get_embedding(query)
    if vector is None:
        return []

    filtering = project_id is not None
    fetch_k = 500 if filtering else min(k * 4, 100)

    vec_rows = db.execute(
        sql(
            "SELECT chunk_id, distance FROM vec_characters "
            "WHERE embedding MATCH :q AND k = :k "
            "ORDER BY distance"
        ),
        {"q": _serialize(_normalize(vector)), "k": fetch_k},
    ).fetchall()

    if not vec_rows:
        return []

    chunk_to_dist = {r[0]: r[1] for r in vec_rows}
    candidate_limit = fetch_k if filtering else k
    top_chars = _resolve_chunks(
        db,
        "character_chunks",
        "character_id",
        list(chunk_to_dist),
        chunk_to_dist,
        candidate_limit,
    )

    if not top_chars:
        return []

    from models import Character  # pyright: ignore[reportImplicitRelativeImport]

    char_ids = [cid for cid, _ in top_chars]
    char_query = db.query(Character).filter(Character.id.in_(char_ids))

    if project_id is not None:
        char_query = char_query.filter(Character.project_id == project_id)

    characters = char_query.all()
    char_map = {c.id: c for c in characters}

    results: list[dict[str, object]] = []
    for char_id, distance in top_chars:
        char = char_map.get(char_id)
        if char:
            results.append(
                {
                    "character_id": char.id,
                    "project_id": char.project_id,
                    "name": char.name,
                    "aliases": char.aliases,
                    "description_preview": (char.description[:400] if char.description else None),
                    "distance": distance,
                }
            )
            if len(results) == k:
                break
    return results
