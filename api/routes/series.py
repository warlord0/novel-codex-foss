import logging
import uuid
from pathlib import Path
from typing import Annotated

import aiofiles
from database import get_db
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from models import Series  # Import the Series model
from sqlalchemy.orm import Session

SERIES_NOT_FOUND_MESSAGE = "Series not found"

logger = logging.getLogger(__name__)

# Upload configuration constants (shared with books)
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_DIMENSION = 5000

router = APIRouter(
    prefix="/series",
    tags=["Series"],
    responses={404: {"description": "Not found"}},
)


# Create/read/search/update/delete all moved to GraphQL (see
# archive/graphql-poc-proposal.md, REST retirement phase). Only
# the cover-image upload below stays REST (multipart file I/O).


def _validate_image_file(file: UploadFile) -> str:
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
        file_extension = ".jpg"

    return file_extension


def _validate_image_content(contents: bytes) -> tuple[int, int]:
    """Validate image content and dimensions, return width and height."""
    import io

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


def _delete_old_cover_image(old_path: str | None) -> None:
    """Delete old cover image file if it exists."""
    if not old_path:
        return

    old_image_path = Path(old_path)
    if old_image_path.exists():
        try:
            old_image_path.unlink()
            logger.info(f"Deleted old series cover image: {old_image_path}")
        except PermissionError as e:
            logger.warning(f"Permission denied deleting old cover image {old_image_path}: {e}")
        except FileNotFoundError:
            pass
        except OSError as e:
            logger.error(f"Error deleting old cover image {old_image_path}: {e}")


@router.post("/{series_id}/cover-image")
async def upload_series_cover(
    series_id: int,
    file: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
):
    """
    Upload a cover image for a series.

    Security validations:
    - File size limit: 10MB
    - Allowed formats: JPEG, PNG, WebP
    - Image dimension limit: 5000x5000px
    - Validates actual image content (not just extension)
    """
    # Verify series exists
    series = db.query(Series).filter(Series.id == series_id).first()
    if series is None:
        raise HTTPException(status_code=404, detail=SERIES_NOT_FOUND_MESSAGE)

    # Validate file type and extension
    file_extension = _validate_image_file(file)

    # Read file contents
    try:
        contents = await file.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading file: {str(e)}") from e

    # Validate file size
    file_size = len(contents)
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size: {MAX_FILE_SIZE / (1024 * 1024):.0f}MB",
        )

    # Validate image content and get dimensions
    width, height = _validate_image_content(contents)

    # Create uploads directory and generate filename
    upload_dir = Path("uploads/series-covers")
    upload_dir.mkdir(parents=True, exist_ok=True)
    unique_filename = f"{series_id}_{uuid.uuid4().hex}{file_extension}"
    file_path = upload_dir / unique_filename

    # Delete old cover image if exists
    _delete_old_cover_image(series.cover_image)

    # Save the new file
    try:
        async with aiofiles.open(file_path, "wb") as f:
            _ = await f.write(contents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving file: {str(e)}") from e

    # Update series with new cover image path
    series.cover_image = str(file_path)
    db.commit()
    db.refresh(series)

    return {
        "message": "Cover image uploaded successfully",
        "cover_image": series.cover_image,
        "size_bytes": file_size,
        "dimensions": f"{width}x{height}",
    }
