"""Database backup endpoints: consistent SQLite snapshots via VACUUM INTO.

VACUUM INTO produces a compact, transactionally-consistent copy of the live
database — safe to run while the app is serving requests, and (unlike copying
the raw file) safe for external backup tools to pick up even in WAL mode,
where the .db file alone doesn't contain un-checkpointed writes.

Backups land in BACKUP_DIR (default: a ``backups/`` directory beside the
database file). BACKUP_KEEP (default 7) newest snapshots are retained;
older ones are pruned after each successful backup.
"""

import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from database import get_db  # pyright: ignore[reportImplicitRelativeImport]
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/backups",
    tags=["Backups"],
    responses={404: {"description": "Not found"}},
)

BACKUP_PREFIX = "novel_codex-"
_BACKUP_NAME = re.compile(r"^novel_codex-\d{8}-\d{6}\.db$")


class BackupInfo(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime


class BackupCreateResponse(BaseModel):
    backup: BackupInfo
    pruned: list[str]


def _backup_dir(db: Session) -> Path:
    configured = os.getenv("BACKUP_DIR")
    if configured:
        directory = Path(configured)
    else:
        database = db.get_bind().engine.url.database
        if not database or database == ":memory:":
            raise HTTPException(
                status_code=400,
                detail="Set BACKUP_DIR to use backups with a non-file database",
            )
        directory = Path(database).resolve().parent / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _backup_info(path: Path) -> BackupInfo:
    stat = path.stat()
    return BackupInfo(
        filename=path.name,
        size_bytes=stat.st_size,
        created_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
    )


def _prune(directory: Path) -> list[str]:
    keep = int(os.getenv("BACKUP_KEEP", "7"))
    if keep <= 0:
        return []
    # Timestamped names sort chronologically; only prune files we created
    backups = sorted(
        p for p in directory.glob(f"{BACKUP_PREFIX}*.db") if _BACKUP_NAME.match(p.name)
    )
    pruned: list[str] = []
    for old in backups[: max(0, len(backups) - keep)]:
        old.unlink()
        pruned.append(old.name)
    return pruned


@router.post("/", response_model=BackupCreateResponse)
def create_backup(db: Annotated[Session, Depends(get_db)]):
    """Create a consistent snapshot of the database via ``VACUUM INTO``.

    Returns the new backup's details plus any older snapshots pruned by the
    retention policy (``BACKUP_KEEP``, default 7).
    """
    directory = _backup_dir(db)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = directory / f"{BACKUP_PREFIX}{timestamp}.db"
    if target.exists():
        raise HTTPException(status_code=409, detail="A backup for this second already exists")

    # VACUUM cannot run inside a transaction, so it needs its own raw
    # connection rather than the request session (which has one open)
    raw = db.get_bind().engine.raw_connection()
    try:
        cursor = raw.cursor()
        cursor.execute("VACUUM INTO ?", (str(target),))
        cursor.close()
    except Exception as e:
        logger.error("Backup failed: %s", e, exc_info=True)
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Backup failed: {e}") from e
    finally:
        raw.close()

    pruned = _prune(directory)
    logger.info("Created backup %s (pruned %d)", target.name, len(pruned))
    return BackupCreateResponse(backup=_backup_info(target), pruned=pruned)


@router.get("/", response_model=list[BackupInfo])
def list_backups(db: Annotated[Session, Depends(get_db)]):
    """List existing backups, newest first."""
    directory = _backup_dir(db)
    backups = [
        _backup_info(p)
        for p in directory.glob(f"{BACKUP_PREFIX}*.db")
        if _BACKUP_NAME.match(p.name)
    ]
    return sorted(backups, key=lambda b: b.filename, reverse=True)
