"""Bulk re-index all existing content into the sqlite-vec and FTS5 tables.

Run inside the API container:
    python scripts/reindex_embeddings.py [--chapters] [--lore] [--characters] [--fts]

With no flags all three embedding tables AND all three FTS tables are reindexed.

Embedding flags (--chapters / --lore / --characters):
    Each entity is split into overlapping 500-word chunks before embedding.
    Existing vectors for each entity are replaced (DELETE + INSERT).
    Items with no content/description are skipped, and entries left behind by
    deleted, archived or emptied items are removed.
    Errors are logged and skipped so a single Ollama timeout doesn't abort the run.

FTS flag (--fts):
    Rebuilds the FTS5 full-text search tables (fts_chapters, fts_lore_documents,
    fts_characters) from the primary database.  This is fast — no Ollama calls.
    Use this after migrating existing data or if the FTS index gets out of sync.
    When combined with entity flags only the matching FTS tables are rebuilt.
    When used alone (--fts only) all three FTS tables are rebuilt.
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

# Ensure the api/ directory is on sys.path so the app modules resolve
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import SessionLocal, create_fts_tables, create_vec_tables  # noqa: E402
from models import Chapter, Character, LoreDocument  # noqa: E402
from services.embeddings import _delete_chunks, _upsert_chunks  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

# ── Helpers ────────────────────────────────────────────────────────────────────


def _fmt_eta(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s"


def _progress(label: str, done: int, total: int, start: float, errors: int, chunks: int) -> None:
    pct = done / total * 100
    elapsed = time.monotonic() - start
    rate = done / elapsed if elapsed > 0 else 0
    eta = (total - done) / rate if rate > 0 else 0
    bar_width = 30
    filled = int(bar_width * done / total)
    bar = "█" * filled + "░" * (bar_width - filled)
    err_str = f"  {errors} err" if errors else ""
    chunk_str = f"  {chunks} chunks" if chunks else ""
    print(
        f"\r{label}  [{bar}] {done}/{total} ({pct:.0f}%)  "
        f"{rate:.1f}/s  ETA {_fmt_eta(eta)}{err_str}{chunk_str}",
        end="",
        flush=True,
    )


# ── Reindex functions ──────────────────────────────────────────────────────────


def _remove_orphans(
    db: Session,
    label: str,
    wanted_ids: set[int],
    chunk_table: str,
    vec_table: str,
    entity_col: str,
) -> None:
    """Drop embeddings for entities that should no longer be indexed."""
    indexed = db.execute(
        text(f"SELECT DISTINCT {entity_col} FROM {chunk_table}")  # nosec B608
    ).fetchall()
    orphans = {row[0] for row in indexed} - wanted_ids
    for entity_id in orphans:
        _delete_chunks(db, chunk_table, vec_table, entity_col, entity_id)
    if orphans:
        print(f"{label}  removed {len(orphans)} orphaned: {sorted(orphans)}")


async def _reindex(
    db: Session,
    label: str,
    rows: list[tuple[int, str]],
    chunk_table: str,
    vec_table: str,
    entity_col: str,
) -> tuple[int, int, int]:
    """Embed all rows and upsert into vec tables.

    Returns ``(entities_indexed, total_chunks, errors)``.
    """
    _remove_orphans(
        db,
        label,
        {entity_id for entity_id, _ in rows},
        chunk_table,
        vec_table,
        entity_col,
    )

    total = len(rows)
    if total == 0:
        print(f"{label}  — nothing to index")
        return 0, 0, 0

    entities_ok = 0
    total_chunks = 0
    errors = 0
    start = time.monotonic()

    for entity_id, content in rows:
        ok, err = await _upsert_chunks(db, chunk_table, vec_table, entity_col, entity_id, content)
        total_chunks += ok
        if err:
            errors += err
        else:
            entities_ok += 1
        _progress(label, entities_ok + (1 if err else 0), total, start, errors, total_chunks)

    print()  # newline after progress bar
    return entities_ok, total_chunks, errors


async def reindex_chapters() -> tuple[int, int, int]:
    """Embed all chapters that have content. Returns (entities, chunks, errors)."""
    db = SessionLocal()
    try:
        rows = (
            db.query(Chapter.id, Chapter.content)
            .filter(Chapter.content.isnot(None), Chapter.content != "")
            .order_by(Chapter.id)
            .all()
        )
        return await _reindex(
            db, "chapters  ", rows, "chapter_chunks", "vec_chapters", "chapter_id"
        )
    finally:
        db.close()


async def reindex_lore() -> tuple[int, int, int]:
    """Embed all unarchived lore documents that have content. Returns (entities, chunks, errors)."""
    db = SessionLocal()
    try:
        rows = (
            db.query(LoreDocument.id, LoreDocument.content)
            .filter(
                LoreDocument.is_archived.is_(False),
                LoreDocument.content.isnot(None),
                LoreDocument.content != "",
            )
            .order_by(LoreDocument.id)
            .all()
        )
        return await _reindex(
            db,
            "lore      ",
            rows,
            "lore_document_chunks",
            "vec_lore_documents",
            "document_id",
        )
    finally:
        db.close()


async def reindex_characters() -> tuple[int, int, int]:
    """Embed all characters that have a description. Returns (entities, chunks, errors)."""
    db = SessionLocal()
    try:
        rows = (
            db.query(Character.id, Character.description)
            .filter(Character.description.isnot(None), Character.description != "")
            .order_by(Character.id)
            .all()
        )
        return await _reindex(
            db,
            "characters",
            rows,
            "character_chunks",
            "vec_characters",
            "character_id",
        )
    finally:
        db.close()


# ── FTS reindex functions ──────────────────────────────────────────────────────


def reindex_chapters_fts() -> int:
    """Rebuild fts_chapters from the chapters table. Returns entity count."""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM fts_chapters"))
        db.commit()

        book_project: dict[int, int | None] = {
            row[0]: row[1]
            for row in db.execute(text("SELECT id, project_id FROM books")).fetchall()
        }
        rows = (
            db.query(Chapter.id, Chapter.title, Chapter.content, Chapter.book_id)
            .filter(Chapter.content.isnot(None), Chapter.content != "")
            .order_by(Chapter.id)
            .all()
        )

        indexed = 0
        for chapter_id, title, content, book_id in rows:
            project_id = book_project.get(book_id)
            db.execute(
                text(
                    "INSERT INTO fts_chapters"
                    "(title, content, chapter_id, book_id, project_id) "
                    "VALUES (:title, :content, :cid, :bid, :pid)"
                ),
                {
                    "title": title or "",
                    "content": content or "",
                    "cid": chapter_id,
                    "bid": book_id,
                    "pid": project_id,
                },
            )
            indexed += 1
        db.commit()
        return indexed
    finally:
        db.close()


def reindex_lore_fts() -> int:
    """Rebuild fts_lore_documents from the lore_documents table. Returns entity count."""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM fts_lore_documents"))
        db.commit()

        rows = (
            db.query(
                LoreDocument.id,
                LoreDocument.title,
                LoreDocument.content,
                LoreDocument.project_id,
                LoreDocument.folder_id,
            )
            .filter(LoreDocument.is_archived.is_(False))
            .order_by(LoreDocument.id)
            .all()
        )

        indexed = 0
        for doc_id, title, content, project_id, folder_id in rows:
            db.execute(
                text(
                    "INSERT INTO fts_lore_documents"
                    "(title, content, document_id, project_id, folder_id) "
                    "VALUES (:title, :content, :did, :pid, :fid)"
                ),
                {
                    "title": title or "",
                    "content": content or "",
                    "did": doc_id,
                    "pid": project_id,
                    "fid": folder_id,
                },
            )
            indexed += 1
        db.commit()
        return indexed
    finally:
        db.close()


def reindex_characters_fts() -> int:
    """Rebuild fts_characters from the characters table. Returns entity count."""
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM fts_characters"))
        db.commit()

        rows = (
            db.query(
                Character.id,
                Character.name,
                Character.aliases,
                Character.description,
                Character.project_id,
            )
            .order_by(Character.id)
            .all()
        )

        indexed = 0
        for char_id, name, aliases, description, project_id in rows:
            db.execute(
                text(
                    "INSERT INTO fts_characters"
                    "(name, aliases, description, character_id, project_id) "
                    "VALUES (:name, :aliases, :description, :cid, :pid)"
                ),
                {
                    "name": name or "",
                    "aliases": aliases or "",
                    "description": description or "",
                    "cid": char_id,
                    "pid": project_id,
                },
            )
            indexed += 1
        db.commit()
        return indexed
    finally:
        db.close()


# ── Entry point ────────────────────────────────────────────────────────────────


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reindex content into sqlite-vec (embeddings) and FTS5 tables"
    )
    parser.add_argument("--chapters", action="store_true", help="Reindex chapter embeddings")
    parser.add_argument("--lore", action="store_true", help="Reindex lore document embeddings")
    parser.add_argument("--characters", action="store_true", help="Reindex character embeddings")
    parser.add_argument(
        "--fts",
        action="store_true",
        help="Rebuild FTS5 tables (fast, no Ollama calls). Rebuilds all three FTS tables.",
    )
    args = parser.parse_args()

    # Default (no flags): reindex everything including FTS
    run_all = not (args.chapters or args.lore or args.characters or args.fts)
    do_chapters = run_all or args.chapters
    do_lore = run_all or args.lore
    do_characters = run_all or args.characters
    do_fts = run_all or args.fts

    print("Ensuring vec and FTS tables exist…")
    create_vec_tables()
    create_fts_tables()

    wall_start = time.monotonic()
    totals = {"entities": 0, "chunks": 0, "errors": 0}

    if do_chapters:
        ent, chk, err = await reindex_chapters()
        totals["entities"] += ent
        totals["chunks"] += chk
        totals["errors"] += err

    if do_lore:
        ent, chk, err = await reindex_lore()
        totals["entities"] += ent
        totals["chunks"] += chk
        totals["errors"] += err

    if do_characters:
        ent, chk, err = await reindex_characters()
        totals["entities"] += ent
        totals["chunks"] += chk
        totals["errors"] += err

    if do_fts:
        print("\nRebuilding FTS5 tables (no Ollama calls)…")
        fts_totals = {"chapters": 0, "lore": 0, "characters": 0}

        print("  fts_chapters      …", end=" ", flush=True)
        fts_totals["chapters"] = reindex_chapters_fts()
        print(f"{fts_totals['chapters']} rows")

        print("  fts_lore_documents…", end=" ", flush=True)
        fts_totals["lore"] = reindex_lore_fts()
        print(f"{fts_totals['lore']} rows")

        print("  fts_characters    …", end=" ", flush=True)
        fts_totals["characters"] = reindex_characters_fts()
        print(f"{fts_totals['characters']} rows")

        fts_total = sum(fts_totals.values())
        print(f"FTS done — {fts_total} rows indexed")

    elapsed = time.monotonic() - wall_start
    print(
        f"\nDone in {_fmt_eta(elapsed)} — "
        f"{totals['entities']} entities, {totals['chunks']} chunks, "
        f"{totals['errors']} errors"
    )
    if totals["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
