import uuid
from pathlib import Path
from typing import Annotated

import aiofiles
import schemas
from database import get_db
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from models import Character
from services.embeddings import (  # pyright: ignore[reportImplicitRelativeImport]
    embed_character,
)
from services.fts_search import (  # pyright: ignore[reportImplicitRelativeImport]
    index_character_fts,
)
from services.spelling import (  # pyright: ignore[reportImplicitRelativeImport]
    convert_to_british,
    count_american_spellings,
)
from sqlalchemy.orm import Session

PORTRAIT_UPLOAD_DIR = Path("uploads/character-portraits")
MAX_PORTRAIT_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _delete_portrait_file(portrait_path: str | None) -> None:
    if not portrait_path:
        return
    path = Path(portrait_path)
    if path.exists():
        path.unlink(missing_ok=True)


def _validate_portrait_upload(file: UploadFile) -> str:
    """Validate MIME type and extension, return extension."""
    if not file.content_type or file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Invalid file type. Allowed: {', '.join(ALLOWED_MIME_TYPES)}",
        )
    filename = file.filename or ""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Invalid file extension. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )
    return ext


CHARACTER_NOT_FOUND_MESSAGE = "Character not found"

router = APIRouter(
    prefix="/characters",
    tags=["Characters"],
    responses={404: {"description": "Not found"}},
)


# Create/read-all/update/delete moved to GraphQL (see
# archive/graphql-poc-proposal.md, REST retirement phase). The
# batch-create and single-get endpoints below stay REST -- MCP still calls
# them directly (create_characters_batch, get_characters_batch tools).
# with-books retired in the tool-surface audit: Character.bookIds (GraphQL)
# now covers get_character_details, which folded in what
# get_character_with_books used to do as a separate tool.
@router.post("/batch", response_model=list[schemas.CharacterResponse])
def create_characters_batch(
    characters: list[schemas.CharacterCreate],
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
):
    """Create multiple characters in one transaction. More efficient than N individual calls."""
    db_characters = [
        Character(
            name=character.name,
            aliases=character.aliases,
            description=character.description,
            skip_in_character_finder=character.skip_in_character_finder,
            project_id=character.project_id,
        )
        for character in characters
    ]
    db.add_all(db_characters)
    db.commit()
    for db_character in db_characters:
        db.refresh(db_character)

    for db_character in db_characters:
        if db_character.description:
            background_tasks.add_task(embed_character, db_character.id, db_character.description)
        background_tasks.add_task(
            index_character_fts,
            db_character.id,
            db_character.name,
            db_character.aliases,
            db_character.description,
            db_character.project_id,
        )

    return db_characters


@router.get("/{character_id}", response_model=schemas.CharacterResponse)
def read_character(character_id: int, db: Annotated[Session, Depends(get_db)]):
    character = db.query(Character).filter(Character.id == character_id).first()
    if character is None:
        raise HTTPException(status_code=404, detail=CHARACTER_NOT_FOUND_MESSAGE)
    return character


@router.get("/{character_id}/spelling-check")
def check_character_spelling(character_id: int, db: Annotated[Session, Depends(get_db)]):
    """Count American spellings in a character's description without transferring the
    description itself. For a retrospective check on a character written before this
    feature existed.
    """
    db_character = db.query(Character).filter(Character.id == character_id).first()
    if db_character is None:
        raise HTTPException(status_code=404, detail=CHARACTER_NOT_FOUND_MESSAGE)

    return {
        "character_id": character_id,
        "american_spellings_count": count_american_spellings(db_character.description),
    }


@router.post("/{character_id}/convert-spelling", response_model=schemas.CharacterResponse)
def convert_character_spelling(
    character_id: int,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
):
    """Replace American spellings in a character's description with British equivalents.
    The previous version is snapshotted to character history automatically.
    """
    db_character = db.query(Character).filter(Character.id == character_id).first()
    if db_character is None:
        raise HTTPException(status_code=404, detail=CHARACTER_NOT_FOUND_MESSAGE)

    if db_character.description:
        db_character.description = convert_to_british(db_character.description)
        db.commit()
        db.refresh(db_character)
        background_tasks.add_task(embed_character, db_character.id, db_character.description)
        background_tasks.add_task(
            index_character_fts,
            db_character.id,
            db_character.name,
            db_character.aliases,
            db_character.description,
            db_character.project_id,
        )

    db_character.american_spellings_count = count_american_spellings(db_character.description)  # type: ignore[attr-defined]
    return db_character


@router.post("/{character_id}/portrait-image")
async def upload_character_portrait(
    character_id: int,
    file: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
):
    """Upload a portrait image for a character."""
    db_character = db.query(Character).filter(Character.id == character_id).first()
    if db_character is None:
        raise HTTPException(status_code=404, detail=CHARACTER_NOT_FOUND_MESSAGE)

    ext = _validate_portrait_upload(file)

    try:
        contents = await file.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading file: {str(e)}") from e

    if len(contents) > MAX_PORTRAIT_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {MAX_PORTRAIT_SIZE // (1024 * 1024)}MB",
        )

    PORTRAIT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    unique_filename = f"{character_id}_{uuid.uuid4().hex}{ext}"
    file_path = PORTRAIT_UPLOAD_DIR / unique_filename

    _delete_portrait_file(db_character.portrait_image)

    try:
        async with aiofiles.open(file_path, "wb") as f:
            _ = await f.write(contents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving file: {str(e)}") from e

    db_character.portrait_image = str(file_path)
    db.commit()
    db.refresh(db_character)

    return {"portrait_image": db_character.portrait_image}


@router.delete("/{character_id}/portrait-image")
def delete_character_portrait(
    character_id: int,
    db: Annotated[Session, Depends(get_db)],
):
    """Remove a character's portrait image."""
    db_character = db.query(Character).filter(Character.id == character_id).first()
    if db_character is None:
        raise HTTPException(status_code=404, detail=CHARACTER_NOT_FOUND_MESSAGE)

    _delete_portrait_file(db_character.portrait_image)
    db_character.portrait_image = None
    db.commit()

    return {"message": "Portrait removed successfully"}
