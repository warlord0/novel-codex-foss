import io
import logging
import uuid
import zipfile
from pathlib import Path
from typing import Annotated

import aiofiles
from database import get_db  # pyright: ignore[reportImplicitRelativeImport]
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from models import (  # pyright: ignore[reportImplicitRelativeImport]
    Act,
    Book,
    Chapter,
    Edition,
)
from sqlalchemy.orm import Session
from utils.cover_thumbnail import generate_cover_thumbnail
from utils.edition_resolver import (  # pyright: ignore[reportImplicitRelativeImport]
    edition_display_label,
    resolve_edition_chapters_and_acts,
)
from utils.epub_generator import (  # pyright: ignore[reportImplicitRelativeImport]
    generate_epub_from_book,
)

logger = logging.getLogger(__name__)

BOOK_NOT_FOUND_MESSAGE = "Book not found"

# Upload configuration constants
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB (reasonable for high-quality book covers)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_DIMENSION = 5000  # 5000x5000 pixels (enough for print quality)

router = APIRouter(
    prefix="/books",
    tags=["Books"],
    responses={404: {"description": "Not found"}},
)


# ── Private helpers ────────────────────────────────────────────────────────────


def _to_kebab(text: str) -> str:
    """Convert text to lowercase kebab-case."""
    return (
        "".join(c if c.isalnum() or c == " " else " " for c in text)
        .strip()
        .lower()
        .replace(" ", "-")
    )


def _assign_chapters_to_acts(chapters: list[Chapter], acts: list[Act]) -> list[tuple[str, Chapter]]:
    """Map each chapter to its act folder name based on sequence numbers."""
    act_map: dict[int, str] = {}
    for act_number, act in enumerate(acts, start=1):
        folder = f"{act_number:02d}-{_to_kebab(act.title or f'act-{act_number}')}"
        if act.starts_at_chapter is not None:
            act_map[act.starts_at_chapter] = folder

    current_folder = ""
    chapter_folders: list[tuple[str, Chapter]] = []
    for chapter in chapters:
        if chapter.sequence in act_map:
            current_folder = act_map[chapter.sequence]
        chapter_folders.append((current_folder, chapter))
    return chapter_folders


def validate_file_type_and_extension(file: UploadFile) -> str:
    """Validate MIME type and file extension, return extension."""
    if not file.content_type or file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed: {', '.join(ALLOWED_MIME_TYPES)}",
        )

    if file.filename:
        file_extension = Path(file.filename).suffix.lower()
        if file_extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file extension. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
            )
    else:
        file_extension = ".jpg"  # Default extension

    return file_extension


def validate_image_content(contents: bytes) -> tuple[int, int]:
    """Validate image content and dimensions, return (width, height)."""
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(contents))

        if not image.format or image.format.lower() not in {"jpeg", "png", "webp"}:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid image format: {image.format or 'unknown'}",
            )

        width, height = image.size
        if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
            raise HTTPException(
                status_code=400,
                detail=f"Image is too large ({width}x{height}px). Please resize it to under {MAX_IMAGE_DIMENSION}px in each dimension.",
            )

        return width, height
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid or corrupted image file: {str(e)}",
        ) from e


def _delete_file(path: Path) -> None:
    """Delete a single file, swallowing expected missing/permission errors."""
    try:
        path.unlink()
    except PermissionError as e:
        logger.warning(f"Permission denied deleting {path}: {e}")
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.error(f"Error deleting {path}: {e}")


def delete_old_cover_image(cover_image_path: str | None, thumbnail_path: str | None = None) -> None:
    """Delete old cover image (and thumbnail if provided) if they exist."""
    if cover_image_path:
        old_image_path = Path(cover_image_path)
        if old_image_path.exists():
            _delete_file(old_image_path)
    if thumbnail_path:
        thumb_path = Path(thumbnail_path)
        if thumb_path.exists():
            _delete_file(thumb_path)


# ── Routes ─────────────────────────────────────────────────────────────────────

# Create/read/search/update/delete, with-characters, characters-batch,
# and the plain characters/chapters list endpoints all moved to GraphQL
# (see archive/graphql-poc-proposal.md, REST retirement phase).


@router.get("/{book_id}/export-epub")
def export_book_as_epub(book_id: int, db: Annotated[Session, Depends(get_db)]):
    """
    Export a book as an ePub file.

    Generates an ePub containing all chapters with book and series metadata.
    """
    book = db.query(Book).filter(Book.id == book_id).first()
    if book is None:
        raise HTTPException(status_code=404, detail=BOOK_NOT_FOUND_MESSAGE)

    try:
        epub_bytes = generate_epub_from_book(db, book, cover_image_dir=Path("uploads/book-covers"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error generating ePub for book {book_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Error generating ePub file") from e

    safe_title = "".join(c if c.isalnum() or c in (" ", "-", "_") else "-" for c in book.title)
    filename = f"{safe_title.strip().replace(' ', '-')}.epub"

    return StreamingResponse(
        epub_bytes,
        media_type="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{book_id}/editions/{edition_id}/export-epub")
def export_book_edition_as_epub(
    book_id: int, edition_id: int, db: Annotated[Session, Depends(get_db)]
):
    """
    Export a book as it stood at a specific past edition.

    Unlike export-epub (always live content -- a preview of the next,
    unreleased edition), this resolves chapters/acts through the edition's
    frozen manifest (see utils/edition_resolver.py), so it reproduces
    exactly what that edition's manuscript looked like even if the book
    has since moved on to a later one. Front matter (title/synopsis/
    dedication) is always the book's current, live text -- an edition
    never freezes it (see the Edition model's docstring).
    """
    book = db.query(Book).filter(Book.id == book_id).first()
    if book is None:
        raise HTTPException(status_code=404, detail=BOOK_NOT_FOUND_MESSAGE)

    edition = db.query(Edition).filter(Edition.id == edition_id, Edition.book_id == book_id).first()
    if edition is None:
        raise HTTPException(status_code=404, detail="Edition not found")

    resolved_chapters, resolved_acts = resolve_edition_chapters_and_acts(db, edition)

    try:
        epub_bytes = generate_epub_from_book(
            db,
            book,
            cover_image_dir=Path("uploads/book-covers"),
            chapters=resolved_chapters,
            acts=resolved_acts,
            edition_label=edition_display_label(edition),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(
            f"Error generating ePub for book {book_id} edition {edition_id}: {e}", exc_info=True
        )
        raise HTTPException(status_code=500, detail="Error generating ePub file") from e

    safe_title = "".join(c if c.isalnum() or c in (" ", "-", "_") else "-" for c in book.title)
    filename = f"{safe_title.strip().replace(' ', '-')}-edition-{edition.edition_number}.epub"

    return StreamingResponse(
        epub_bytes,
        media_type="application/epub+zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{book_id}/export-markdown")
def export_book_as_markdown(book_id: int, db: Annotated[Session, Depends(get_db)]):
    """Export a book's chapters as a zip of Markdown files, organised by act."""
    book = db.query(Book).filter(Book.id == book_id).first()
    if book is None:
        raise HTTPException(status_code=404, detail=BOOK_NOT_FOUND_MESSAGE)

    chapters = db.query(Chapter).filter(Chapter.book_id == book_id).order_by(Chapter.sequence).all()
    if not chapters:
        raise HTTPException(status_code=400, detail="No chapters found for this book")

    acts = db.query(Act).filter(Act.book_id == book_id).order_by(Act.starts_at_chapter).all()
    chapter_folders = _assign_chapters_to_acts(chapters, acts)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for folder, chapter in chapter_folders:
            title_kebab = _to_kebab(chapter.title or f"chapter-{chapter.sequence}")
            filename = f"{chapter.sequence:02d}-{title_kebab}.md"
            path = f"{folder}/{filename}" if folder else filename
            zf.writestr(path, (chapter.content or "").encode("utf-8"))

    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{_to_kebab(book.title)}-markdown.zip"'
        },
    )


@router.post("/{book_id}/cover-image")
async def upload_book_cover(
    book_id: int,
    file: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Upload a cover image for a book.

    Security validations:
    - File size limit: 10MB
    - Allowed formats: JPEG, PNG, WebP
    - Image dimension limit: 5000x5000px
    - Validates actual image content (not just extension)
    """
    book = db.query(Book).filter(Book.id == book_id).first()
    if book is None:
        raise HTTPException(status_code=404, detail=BOOK_NOT_FOUND_MESSAGE)

    file_extension = validate_file_type_and_extension(file)

    try:
        contents = await file.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading file: {str(e)}") from e

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {MAX_FILE_SIZE / (1024 * 1024):.0f}MB",
        )

    width, height = validate_image_content(contents)

    upload_dir = Path("uploads/book-covers")
    upload_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{book_id}_{uuid.uuid4().hex}"
    file_path = upload_dir / f"{stem}{file_extension}"

    delete_old_cover_image(book.cover_image, book.cover_image_thumbnail)

    try:
        async with aiofiles.open(file_path, "wb") as f:
            _ = await f.write(contents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving file: {str(e)}") from e

    try:
        thumb_path = generate_cover_thumbnail(contents, stem)
        book.cover_image_thumbnail = str(thumb_path)
    except Exception as e:
        logger.warning(f"Failed to generate cover thumbnail for book {book_id}: {e}")
        book.cover_image_thumbnail = None

    book.cover_image = str(file_path)
    db.commit()
    db.refresh(book)

    return {
        "message": "Cover image uploaded successfully",
        "cover_image": book.cover_image,
        "cover_image_thumbnail": book.cover_image_thumbnail,
        "size_bytes": len(contents),
        "dimensions": f"{width}x{height}",
    }


@router.delete("/{book_id}/cover-image")
def delete_book_cover(book_id: int, db: Annotated[Session, Depends(get_db)]):
    """Delete the cover image for a book."""
    book = db.query(Book).filter(Book.id == book_id).first()
    if book is None:
        raise HTTPException(status_code=404, detail=BOOK_NOT_FOUND_MESSAGE)

    delete_old_cover_image(book.cover_image, book.cover_image_thumbnail)
    book.cover_image = None
    book.cover_image_thumbnail = None
    db.commit()
    return {"message": "Cover image deleted successfully"}
