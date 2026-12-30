from typing import Annotated

import schemas
from database import get_db
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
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
