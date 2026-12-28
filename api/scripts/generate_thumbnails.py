"""Generate WebP thumbnails for existing book cover images that don't have one.

Run inside the API container:
    python scripts/generate_thumbnails.py

Scans all books with a cover_image but no cover_image_thumbnail, generates a
400px-wide WebP thumbnail, and updates the database record.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from database import SessionLocal  # pyright: ignore[reportImplicitRelativeImport]
from models import Book  # pyright: ignore[reportImplicitRelativeImport]
from utils.cover_thumbnail import (  # pyright: ignore[reportImplicitRelativeImport]
    generate_cover_thumbnail,
)


def generate_thumbnail(image_path: Path, stem: str) -> Path | None:
    try:
        return generate_cover_thumbnail(image_path.read_bytes(), stem)
    except Exception as e:
        print(f"  ERROR: {e}")
        return None


def main() -> None:
    db = SessionLocal()
    try:
        books = (
            db.query(Book)
            .filter(Book.cover_image.isnot(None), Book.cover_image_thumbnail.is_(None))
            .all()
        )
        print(f"Found {len(books)} book(s) needing thumbnails.")

        for book in books:
            image_path = Path(book.cover_image)  # type: ignore[arg-type]
            if not image_path.exists():
                print(f"  [{book.id}] {book.title}: image not found at {image_path}, skipping")
                continue

            stem = image_path.stem
            print(f"  [{book.id}] {book.title}: generating thumbnail...", end=" ")
            thumb_path = generate_thumbnail(image_path, stem)
            if thumb_path:
                book.cover_image_thumbnail = str(thumb_path)
                db.commit()
                print(f"saved to {thumb_path}")
            else:
                print("failed")

        print("Done.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
