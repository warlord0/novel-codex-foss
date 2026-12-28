"""WebP thumbnails for book cover images."""

import io
from pathlib import Path

THUMBNAIL_WIDTH = 400  # px — sufficient for retina card display


def generate_cover_thumbnail(contents: bytes, stem: str) -> Path:
    """Write a WebP thumbnail of a cover image and return its path.

    Images wider than THUMBNAIL_WIDTH are scaled down to it. Narrower images keep their size.
    """
    from PIL import Image

    thumb_dir = Path("uploads/book-covers/thumbnails")
    thumb_dir.mkdir(parents=True, exist_ok=True)

    img = Image.open(io.BytesIO(contents)).convert("RGB")
    orig_w, orig_h = img.size
    thumb_h = int(orig_h * THUMBNAIL_WIDTH / orig_w) if orig_w > THUMBNAIL_WIDTH else orig_h
    thumb_w = min(orig_w, THUMBNAIL_WIDTH)
    img = img.resize((thumb_w, thumb_h), Image.LANCZOS)

    thumb_path = thumb_dir / f"{stem}_thumb.webp"
    img.save(thumb_path, "WEBP", quality=80, method=6)
    return thumb_path
