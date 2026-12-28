"""Load the sample project (api/sample/real-hero) into the database.

Run inside the API container:
    python scripts/load_sample.py

The sample text is CC BY-NC-SA 4.0, not AGPL; see sample/real-hero/LICENSE.md.
Delete the project in the web app to remove it.
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

API_DIR = Path(__file__).parent.parent
# Ensure the api/ directory is on sys.path so the app modules resolve
sys.path.insert(0, str(API_DIR))

from database import SessionLocal, create_fts_tables  # noqa: E402
from models import (  # noqa: E402
    Act,
    Book,
    BookCharacter,
    Chapter,
    Character,
    LoreDocument,
    LoreFolder,
    Project,
    Series,
)
from scripts.reindex_embeddings import (  # noqa: E402
    reindex_chapters_fts,
    reindex_characters_fts,
    reindex_lore_fts,
)
from sqlalchemy.orm import Session  # noqa: E402

SAMPLE_DIR = API_DIR / "sample" / "real-hero"
COVER_PATH = "uploads/book-covers/sample-real-hero.png"


def load_sample(db: Session) -> Project | None:
    """Add the sample project. Returns None if it is already there."""
    data = json.loads((SAMPLE_DIR / "sample.json").read_text(encoding="utf-8"))
    if db.query(Project).filter(Project.title == data["project"]["title"]).first():
        return None

    project = Project(**data["project"])
    db.add(project)
    db.flush()
    series = Series(project_id=project.id, **data["series"])
    db.add(series)
    db.flush()

    book_fields = dict(data["book"])
    published = book_fields.pop("published_date")
    book = Book(
        project_id=project.id,
        series_id=series.id,
        published_date=datetime.fromisoformat(published) if published else None,
        cover_image=COVER_PATH,
        publish_to_web=True,
        word_count=sum(c["word_count"] or 0 for c in data["chapters"]),
        **book_fields,
    )
    db.add(book)
    db.flush()

    db.add_all(Act(book_id=book.id, **act) for act in data["acts"])
    db.add_all(Chapter(book_id=book.id, **chapter) for chapter in data["chapters"])
    for fields in data["characters"]:
        role = fields.pop("role")
        character = Character(project_id=project.id, **fields)
        db.add(character)
        db.flush()
        db.add(BookCharacter(book_id=book.id, character_id=character.id, role=role))

    world = LoreFolder(project_id=project.id, name="World Building")
    db.add(world)
    db.flush()
    folders: dict[str, int] = {}
    for document in data["lore"]:
        name = document.pop("folder")
        if name not in folders:
            folder = LoreFolder(project_id=project.id, parent_folder_id=world.id, name=name)
            db.add(folder)
            db.flush()
            folders[name] = folder.id
        db.add(LoreDocument(project_id=project.id, folder_id=folders[name], **document))

    db.commit()
    return project


def main() -> None:
    with SessionLocal() as db:
        project = load_sample(db)
    if project is None:
        print("The sample project is already loaded.")
        return

    cover = Path(COVER_PATH)
    cover.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAMPLE_DIR / "cover.png", cover)

    create_fts_tables()
    reindex_chapters_fts()
    reindex_lore_fts()
    reindex_characters_fts()
    print("Loaded the sample project 'Real Hero (sample)'.")


if __name__ == "__main__":
    main()
