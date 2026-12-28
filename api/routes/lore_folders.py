"""API routes for managing lore folders.

Write/single-item/flat-list endpoints were retired once the frontend and
MCP fully migrated Lore to GraphQL (archive/graphql-poc-proposal.md).
What's left -- GET / -- stays specifically as the REST comparison baseline
for api/scripts/graphql_benchmark.py; its eager-loading behavior is
deliberately unchanged so the benchmark results already recorded in that
doc stay valid.
"""

from typing import Annotated

import schemas
from database import get_db
from fastapi import APIRouter, Depends
from models import LoreFolder
from sqlalchemy.orm import Session, selectinload

router = APIRouter(
    prefix="/lore-folders",
    tags=["Lore Folders"],
    responses={404: {"description": "Not found"}},
)

LORE_FOLDER_NOT_FOUND = "Lore document not found"


@router.get("/", response_model=list[schemas.LoreFolderResponse])
def read_lore_folders(
    db: Annotated[Session, Depends(get_db)],
    project_id: int | None = None,
):
    """Get lore folders, filtered by project_id.

    This endpoint returns a tree structure of folders. If you want a flat
    list of all folders, you can use the /lore-folders/flat endpoint.
    """
    query = db.query(LoreFolder)

    if project_id:
        query = query.filter(LoreFolder.project_id == project_id)

    # We only want to return the root folders, and the rest will be nested
    query = query.filter(LoreFolder.parent_folder_id.is_(None))

    # Eagerly load nested subfolders and documents
    # We need to recursively load subfolders to get the full tree
    query = query.options(
        selectinload(LoreFolder.documents),
        selectinload(LoreFolder.subfolders).selectinload(LoreFolder.documents),
        selectinload(LoreFolder.subfolders)
        .selectinload(LoreFolder.subfolders)
        .selectinload(LoreFolder.documents),
        selectinload(LoreFolder.subfolders)
        .selectinload(LoreFolder.subfolders)
        .selectinload(LoreFolder.subfolders)
        .selectinload(LoreFolder.documents),
    )

    folders = query.order_by(LoreFolder.position, LoreFolder.name).all()
    return folders
