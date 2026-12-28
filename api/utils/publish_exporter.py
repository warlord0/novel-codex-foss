"""Publish export: write released books to a folder for a website or other importer.

The output is plain files, so any site generator or script can consume it:

    <publish dir>/<series-slug>/metadata.json, series.png
    <publish dir>/<series-slug>/<book-slug>/metadata.json, synopsis.txt,
                                            cover.png, cover.webp, NN-title.epub

The folder is PUBLISH_DIR, or ``publish/`` beside the database file.
"""

import json
import os
import re
import shutil
from pathlib import Path
from typing import TypedDict

from models import Book, Edition, Series
from sqlalchemy.orm import Session

from .edition_resolver import edition_display_label, resolve_edition_chapters_and_acts
from .epub_generator import generate_epub_from_book


def publish_dir(db: Session) -> Path:
    """The only folder the publish export writes to. Never taken from a request."""
    configured = os.getenv("PUBLISH_DIR")
    if configured:
        return Path(configured)
    database = db.get_bind().engine.url.database
    if not database or database == ":memory:":
        raise ValueError("Set PUBLISH_DIR to use publish export with a non-file database")
    return Path(database).parent / "publish"


class ExportStats(TypedDict):
    series_exported: int
    books_exported: int
    errors: list[str]


def slugify(text: str) -> str:
    """Convert text to URL-friendly slug."""
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[-\s]+", "-", text).strip("-")


AGE_RATING_ORDER = ["0-2", "3-5", "6-8", "9-12", "13-17", "18+"]


def _derive_series_rating(books: list[Book], series: Series) -> str:
    """Return unique age ratings from books, ordered canonically. Falls back to series.rating."""
    seen: set[str] = set()
    ordered: list[str] = []
    for book in books:
        if book.age_rating and book.age_rating not in seen:
            seen.add(book.age_rating)
            ordered.append(book.age_rating)

    if ordered:
        # Sort by canonical order, unknowns go last
        ordered.sort(key=lambda r: AGE_RATING_ORDER.index(r) if r in AGE_RATING_ORDER else 999)
        return ", ".join(ordered)

    return series.rating or "General"


def _export_series_metadata(series: Series, series_dir: Path, books: list[Book]) -> None:
    """Export series metadata to metadata.json."""
    genres_list = []
    if series.genres:
        genres_list = [g.strip() for g in series.genres.split(",") if g.strip()]

    metadata = {
        "series_title": series.title,
        "genres": genres_list,
        "rating": _derive_series_rating(books, series),
        "description": series.description or "",
    }

    metadata_file = series_dir / "metadata.json"
    with open(metadata_file, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4)

    print(f"  Exported series metadata: {metadata_file}")


def _export_series_cover(series: Series, series_dir: Path) -> None:
    """Copy series cover image if it exists."""
    if not series.cover_image:
        return

    source_path = Path(series.cover_image)
    if not source_path.exists():
        print(f"  Warning: Series cover image not found: {source_path}")
        return

    dest_path = series_dir / "series.png"
    shutil.copy2(source_path, dest_path)
    print(f"  Exported series cover: {dest_path}")


def _export_book_metadata(book: Book, series_title: str, book_dir: Path, book_num: int) -> None:
    """Export book metadata to metadata.json."""
    # ASINs are written in urn:AMAZON: form
    asin_value = ""
    if book.asin:
        # If it's already in urn:AMAZON: format, use as-is
        if book.asin.startswith("urn:AMAZON:"):
            asin_value = book.asin
        else:
            asin_value = f"urn:AMAZON:{book.asin}"

    metadata = {
        "series-title": series_title,
        "num": book_num,
        "title": book.title,
        "ASIN": asin_value,
        "published_date": book.published_date.strftime("%Y-%m-%d") if book.published_date else "",
        "goodreads_id": book.goodreads_id or "",
        "rating": book.age_rating or "",
    }

    metadata_file = book_dir / "metadata.json"
    with open(metadata_file, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4)

    print(f"    Exported book metadata: {metadata_file}")


def _export_book_synopsis(synopsis: str | None, book_dir: Path) -> None:
    """Export a book's synopsis to synopsis.txt.

    Takes the synopsis text explicitly for testability -- _export_book
    always passes the book's live synopsis (editions never freeze front
    matter, see the Edition model's docstring), so this sidecar file and
    the EPUB sitting next to it always agree.
    """
    synopsis_file = book_dir / "synopsis.txt"
    with open(synopsis_file, "w", encoding="utf-8") as f:
        f.write(synopsis or "")

    print(f"    Exported synopsis: {synopsis_file}")


def _export_book_cover(book: Book, book_dir: Path) -> None:
    """Copy book cover image and thumbnail if they exist."""
    if not book.cover_image:
        print("    No cover image to export")
        return

    # Always export the original as cover.png (a fixed name importers can rely on)
    original_path = Path(book.cover_image)
    if original_path.exists():
        shutil.copy2(original_path, book_dir / "cover.png")
        print(f"    Exported cover: {book_dir / 'cover.png'}")
    else:
        print(f"    Warning: Cover image not found: {original_path}")
        return

    # Also export the WebP thumbnail when available (smaller; a site can use either)
    if book.cover_image_thumbnail:
        thumb_path = Path(book.cover_image_thumbnail)
        if thumb_path.exists():
            shutil.copy2(thumb_path, book_dir / "cover.webp")
            print(f"    Exported cover thumbnail: {book_dir / 'cover.webp'}")


def _export_book_epub(
    db: Session,
    book: Book,
    edition: Edition,
    book_dir: Path,
    book_num: int,
) -> None:
    """Generate and export the EPUB for a book's published edition.

    Resolves chapters/acts through the edition's frozen manifest (see
    utils/edition_resolver.py) rather than live content -- publishing should
    only ever see a released, immutable manuscript, never a half-finished
    draft. Front matter (title/synopsis/dedication) is always the book's
    current, live text regardless -- an edition never freezes it (see the
    Edition model's docstring).
    """
    try:
        resolved_chapters, resolved_acts = resolve_edition_chapters_and_acts(db, edition)
        epub_bytes = generate_epub_from_book(
            db,
            book,
            chapters=resolved_chapters,
            acts=resolved_acts,
            edition_label=edition_display_label(edition),
        )

        # Create filename: XX-slugified-title.epub (lowercase, dashes, zero-padded seq)
        book_slug = slugify(book.title)
        filename = f"{book_num:02d}-{book_slug}.epub"

        epub_file = book_dir / filename
        with open(epub_file, "wb") as f:
            f.write(epub_bytes.read())

        print(f"    Exported EPUB: {epub_file}")
    except ValueError as e:
        print(f"    Warning: Could not generate EPUB: {e}")


def _export_book(
    db: Session,
    book: Book,
    series: Series,
    series_dir: Path,
    is_standalone: bool,
    stats: ExportStats,
) -> None:
    """Export a single book's files into the series directory.

    Skips the book entirely (no metadata/synopsis/cover/EPUB written) if it
    has no published edition yet -- a website should only ever see released
    state, and partial artifacts (a metadata page with no downloadable
    EPUB) would be a confusing half-published entry on the live site.

    The book's directory is always named from its title slug alone, never
    from series_number -- this used to be a Standalone-only convention;
    generalised to every series after two genuinely unordered prequels
    (same series, series_number both 0 by design -- they aren't meant to
    be read in a particular order) both got exported as directory "00-"
    and, worse, both showed up with metadata.json's "num" reading 1
    (`series_number or 1` silently coerces an explicit 0 to 1, since 0 is
    falsy in Python). Two books that legitimately share a series_number is
    not a mistake to prevent -- it's the "Origins" series' actual model --
    so the fix generalises the one naming scheme that's already collision-
    proof (slug-only, proven by Standalone) rather than trying to keep
    inventing per-series numbering rules. series_number is still passed
    through to metadata.json's "num" field and the EPUB filename below,
    now correctly preserving an explicit 0 instead of coercing it to 1 --
    the consuming site decides what a shared or absent number means,
    this export just stops lying about what's actually stored.
    """
    edition = (
        db.query(Edition)
        .filter(Edition.book_id == book.id)
        .order_by(Edition.edition_number.desc())
        .first()
    )
    if edition is None:
        print(f"    Skipping '{book.title}' -- no published edition yet")
        return

    book_dir_name = slugify(book.title)
    book_num = book.series_number if book.series_number is not None else 1
    effective_series_title = book.title if is_standalone else series.title

    book_dir = series_dir / book_dir_name
    book_dir.mkdir(parents=True, exist_ok=True)

    _export_book_metadata(book, effective_series_title, book_dir, book_num)
    _export_book_synopsis(book.synopsis, book_dir)
    _export_book_cover(book, book_dir)
    _export_book_epub(db, book, edition, book_dir, book_num)
    stats["books_exported"] += 1


def export_for_publishing(db: Session, output_path: Path) -> ExportStats:
    """
    Export all publishable books into output_path.

    Args:
        db: Database session
        output_path: Folder to write into (the API passes publish_dir())

    Returns:
        Dictionary with export statistics
    """
    # Create output directory if it doesn't exist
    output_path.mkdir(parents=True, exist_ok=True)

    stats: ExportStats = {
        "series_exported": 0,
        "books_exported": 0,
        "errors": [],
    }

    # Get all books marked for web publishing, grouped by series
    publishable_books = (
        db.query(Book)
        .filter(Book.publish_to_web == True)  # noqa: E712 - SQLite needs == for boolean
        .filter(Book.series_id.isnot(None))
        .order_by(Book.series_id, Book.series_number)
        .all()
    )

    if not publishable_books:
        print("No books marked for web publishing found.")
        return stats

    # Group books by series
    series_books: dict[int, list[Book]] = {}
    for book in publishable_books:
        if book.series_id not in series_books:
            series_books[book.series_id] = []
        series_books[book.series_id].append(book)

    # Export each series
    for series_id, books in series_books.items():
        series = db.query(Series).filter(Series.id == series_id).first()
        if not series:
            stats["errors"].append(f"Series {series_id} not found")
            continue

        print(f"\nExporting series: {series.title}")

        # Create series directory
        series_slug = slugify(series.title)
        series_dir = output_path / series_slug
        series_dir.mkdir(parents=True, exist_ok=True)

        # Export series metadata and cover
        _export_series_metadata(series, series_dir, books)
        _export_series_cover(series, series_dir)

        stats["series_exported"] += 1

        is_standalone = series.title.lower() == "standalone"

        # Directories are named from the title slug alone (see _export_book's
        # docstring for why) -- the only way two books can now collide is
        # sharing that slug, i.e. genuinely identical (or near-identical)
        # titles within the same series. Rare, but silent data loss (one
        # book's files overwriting the other's) is worse than a loud
        # warning, so check up front rather than letting it happen quietly.
        slug_counts: dict[str, int] = {}
        for book in books:
            slug = slugify(book.title)
            slug_counts[slug] = slug_counts.get(slug, 0) + 1
        for slug, count in slug_counts.items():
            if count > 1:
                error_msg = (
                    f"Series '{series.title}': {count} books share the directory "
                    f"'{slug}' (identical or near-identical titles) -- their exported "
                    "files will overwrite each other. Rename one to disambiguate."
                )
                print(f"    WARNING: {error_msg}")
                stats["errors"].append(error_msg)

        for book in books:
            print(f"  Exporting book: {book.title}")
            try:
                _export_book(db, book, series, series_dir, is_standalone, stats)
            except Exception as e:
                error_msg = f"Error exporting book '{book.title}': {str(e)}"
                print(f"    ERROR: {error_msg}")
                stats["errors"].append(error_msg)

    print(f"\nExport complete: {stats['series_exported']} series, {stats['books_exported']} books")
    if stats["errors"]:
        print(f"Errors: {len(stats['errors'])}")

    return stats
