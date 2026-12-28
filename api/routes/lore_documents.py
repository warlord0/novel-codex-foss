"""API routes for managing lore documents.

Most of this router was retired once the frontend and MCP fully migrated
Lore to GraphQL (archive/graphql-poc-proposal.md) -- what's left
is exactly what still has a real REST-only consumer: bulk import (no
GraphQL equivalent, explicitly out of scope) and the two spelling-utility
actions (also never brought into GraphQL scope).
"""

from typing import Annotated

import schemas
from database import get_db
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from models import LoreDocument
from services.embeddings import (
    embed_lore_document,  # pyright: ignore[reportImplicitRelativeImport]
)
from services.fts_search import (  # pyright: ignore[reportImplicitRelativeImport]
    index_lore_document_fts,
)
from services.spelling import (  # pyright: ignore[reportImplicitRelativeImport]
    convert_to_british,
    count_american_spellings,
)
from sqlalchemy.orm import Session

router = APIRouter(
    prefix="/lore-documents",
    tags=["Lore Documents"],
    responses={404: {"description": "Not found"}},
)

LORE_DOCUMENT_NOT_FOUND = "Lore document not found"


@router.post("/batch", response_model=list[schemas.LoreDocumentResponse])
def create_lore_documents_batch(
    documents: list[schemas.LoreDocumentCreate],
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
):
    """Create multiple lore documents in one transaction. More efficient than N individual calls."""
    db_documents = [
        LoreDocument(
            project_id=document.project_id,
            folder_id=document.folder_id,
            title=document.title,
            content=document.content,
            position=document.position,
        )
        for document in documents
    ]
    db.add_all(db_documents)
    db.commit()
    for db_document in db_documents:
        db.refresh(db_document)

    for db_document in db_documents:
        if db_document.content:
            background_tasks.add_task(embed_lore_document, db_document.id, db_document.content)
            background_tasks.add_task(
                index_lore_document_fts,
                db_document.id,
                db_document.title,
                db_document.content,
                db_document.project_id,
                db_document.folder_id,
            )

    return db_documents


@router.get("/{document_id}/spelling-check")
def check_lore_document_spelling(document_id: int, db: Annotated[Session, Depends(get_db)]):
    """Count American spellings in a lore document's content without transferring the content
    itself. For a retrospective check on a document written before this feature existed.
    """
    db_document = db.query(LoreDocument).filter(LoreDocument.id == document_id).first()
    if db_document is None:
        raise HTTPException(status_code=404, detail=LORE_DOCUMENT_NOT_FOUND)

    return {
        "document_id": document_id,
        "american_spellings_count": count_american_spellings(db_document.content),
    }


@router.post("/{document_id}/convert-spelling", response_model=schemas.LoreDocumentResponse)
def convert_lore_document_spelling(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
):
    """Replace American spellings in a lore document's content with British equivalents.
    The previous version is snapshotted to lore history automatically.
    """
    db_document = db.query(LoreDocument).filter(LoreDocument.id == document_id).first()
    if db_document is None:
        raise HTTPException(status_code=404, detail=LORE_DOCUMENT_NOT_FOUND)

    if db_document.content:
        db_document.content = convert_to_british(db_document.content)
        db.commit()
        db.refresh(db_document)
        if not db_document.is_archived:
            background_tasks.add_task(embed_lore_document, db_document.id, db_document.content)
            background_tasks.add_task(
                index_lore_document_fts,
                db_document.id,
                db_document.title,
                db_document.content,
                db_document.project_id,
                db_document.folder_id,
            )

    db_document.american_spellings_count = count_american_spellings(db_document.content)  # type: ignore[attr-defined]
    return db_document
