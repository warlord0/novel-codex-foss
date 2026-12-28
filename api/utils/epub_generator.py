"""ePub generation utilities for Novel Codex API."""

import html
import io
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import markdown
from ebooklib import epub  # pyright: ignore[reportMissingTypeStubs]
from ebooklib.epub import EpubHtml  # pyright: ignore[reportMissingTypeStubs]
from models import (  # pyright: ignore[reportImplicitRelativeImport]
    Act,
    Book,
    Chapter,
    Series,
)
from sqlalchemy.orm import Session


@dataclass
class ResolvedChapter:
    """A chapter's content as resolved for a specific export -- either the
    live `Chapter` row, or (see api/utils/edition_resolver.py) a past
    edition's content resolved from chapter_history. Carries exactly the
    attributes `_add_chapter_to_epub` reads off a `Chapter`, so the two are
    interchangeable at every call site below.
    """

    sequence: int
    title: str
    content: str | None


@dataclass
class ResolvedAct:
    """An act's structure as resolved for a specific export. Carries exactly
    the attributes `_add_act_separator_to_epub` reads off an `Act`.
    """

    sequence: int
    title: str | None
    description: str | None
    starts_at_chapter: int


DEFAULT_CSS = """
body {
    margin: 1em;
    font-family: "Crimson Text", Georgia, serif;
    line-height: 1.5;
    font-size: 1em;
}
h1, h2, h3, h4, h5, h6 {
    font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
    line-height: 1.2;
    margin-top: 2em;
    margin-bottom: 1em;
}
h1 {
    text-align: center;
    font-size: 2em;
}
h2 {
    font-size: 1.5em;
}
p {
    margin: 1em 0;
    text-align: justify;
}

p:first-of-type::first-letter {
  font-size: 4em;
  float: left;
  padding-right: 8px;
  line-height: 0.8;
  margin-top: 2px;
}
table {
    border-collapse: collapse;
    width: 100%;
    margin: 1em 0;
    font-size: 0.9em;
}
th, td {
    border: 1px solid #ccc;
    padding: 0.5em 0.75em;
    text-align: left;
}
th {
    background-color: #f5f5f5;
    font-weight: bold;
}
tr:nth-child(even) td {
    background-color: #fafafa;
}
.cover img {
    max-width: 100%;
    height: 100vh;
    margin: 0;
    padding: 0;
}
"""

ACT_SEPARATOR_CSS = """
.act-separator {
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    min-height: 90vh;
    text-align: center;
    page-break-before: always;
    page-break-after: always;
}

.act-separator h1 {
    font-size: 3em;
    text-transform: uppercase;
    letter-spacing: 0.2em;
    margin-bottom: 0.5em;
    font-weight: bold;
}

.act-separator .act-description {
    font-style: italic;
    font-size: 1.2em;
    max-width: 80%;
    line-height: 1.6;
    opacity: 0.8;
}

/* Disable drop cap on act separator pages */
.act-separator p:first-of-type::first-letter {
    font-size: inherit;
    float: none;
    padding-right: 0;
    line-height: inherit;
    margin-top: 0;
}
"""

DEDICATION_CSS = """
.dedication {
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    min-height: 90vh;
    text-align: center;
    page-break-before: always;
    page-break-after: always;
}

.dedication p {
    font-size: 1.2em;
    line-height: 1.8;
    max-width: 70%;
    text-align: center;
    margin: 0.5em auto;
}

.dedication em {
    display: block;
    margin-top: 1em;
    opacity: 0.8;
}

/* Disable drop cap on the dedication page */
.dedication p:first-of-type::first-letter {
    font-size: inherit;
    float: none;
    padding-right: 0;
    line-height: inherit;
    margin-top: 0;
}
"""


def _author_name() -> str:
    """The name printed in EPUBs as author and publisher; empty if not configured."""
    return (os.getenv("AUTHOR_NAME") or "").strip()


def _book_license() -> str:
    """The licence sentence(s) printed after the copyright line."""
    return (os.getenv("BOOK_LICENSE") or "").strip() or "All rights reserved."


def _author_website() -> str:
    """Optional website promoted on the title page; empty if not configured."""
    return (os.getenv("AUTHOR_WEBSITE") or "").strip()


def _convert_text_to_html(text: str) -> str:
    """Convert plain text to HTML paragraphs. Each blank line indicates a new paragraph."""
    if not text:
        return ""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "\n".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)


def _create_title_page(
    book: Book, series: Series | None, synopsis: str | None, edition_label: str | None = None
) -> str:
    """Create the title page HTML content.

    `synopsis` is an explicit parameter rather than reading `book.synopsis`
    directly, for testability -- `generate_epub_from_book` always passes
    the book's live synopsis, even when exporting a past edition (editions
    never freeze front matter, see the Edition model's docstring).

    `edition_label` (e.g. "Second Edition" or "Edition 3") is the only
    reader-visible record that this export corresponds to a specific
    published edition -- omitted (None) for a live/draft export, which has
    no edition to name.
    """
    current_year = datetime.now(UTC).year

    is_real_series = series and series.title.lower() != "standalone" and book.series_number
    series_title = html.escape(series.title) if is_real_series else ""
    title = html.escape(book.title)
    series_info = f"Book {book.series_number}" if is_real_series else ""

    # Use the resolved synopsis if available (processed as markdown)
    synopsis_html = ""
    if synopsis and synopsis.strip():
        synopsis_html = markdown.markdown(synopsis, extensions=["tables"])

    # Use published_date if available, otherwise current year
    if book.published_date:
        published_year = book.published_date.year
    else:
        published_year = current_year

    author = html.escape(_author_name())
    byline = f"<h3>Author: {author}</h3>\n<p/>\n<p>Published by: {author}</p>" if author else "<p/>"

    website = html.escape(_author_website(), quote=True)
    promo = (
        f'<p>This book, and many others by the author, are available at <a href="{website}">{website}</a>.</p>'
        if website
        else ""
    )

    html_content = f"""<h1>{series_title}</h1>
<h2>{title}</h2>
<h3>{series_info}</h3>
{byline}
<p>Published: {published_year}</p>
{f"<p>{html.escape(edition_label)}</p>" if edition_label else ""}
{f"<h2>Synopsis</h2>{synopsis_html}" if synopsis_html else ""}
{promo}
<h3>Copyright and Disclaimer</h3>
<p>Copyright © {published_year}{f" {author}" if author else ""}. {html.escape(_book_license())}</p>
<p>This is a work of fiction. Names, characters, businesses, places, events,
locales, and incidents are either the products of the author's imagination or
used in a fictitious manner. Any resemblance to actual persons, living or dead,
or actual events is purely coincidental. The author makes no claims to the
accuracy or authenticity of any facts, locations, or events described in this
novel. All characters, dialogue, and content in this book are entirely
fictional, and no identification with actual persons (living or deceased),
organisations, products, or events is intended or should be inferred.</p>"""

    return html_content


def _create_dedication_page(dedication: str) -> str:
    """Create the HTML content for a book's dedication page.

    Rendered as markdown (like the synopsis) so the author can italicise an
    attribution line themselves with `*text*` rather than us guessing
    structure. Takes the dedication text explicitly, for testability --
    `generate_epub_from_book` always passes the book's live dedication.
    """
    dedication_html = markdown.markdown(dedication, extensions=["tables"])
    return f"""<div class="dedication">
{dedication_html}
</div>"""


def _markdown_to_xhtml(md_text: str) -> str:
    """Convert Markdown to XHTML."""
    if not md_text.strip():
        raise ValueError("Markdown content is empty or whitespace only.")

    # Convert Markdown to HTML using markdown library (with tables extension)
    return markdown.markdown(md_text, extensions=["tables"])


def _add_chapter_to_epub(
    book_epub: epub.EpubBook, chapter: Chapter | ResolvedChapter, style: epub.EpubItem
) -> epub.EpubHtml | None:
    """Add a chapter to the EPUB book.

    Accepts either a live `Chapter` or a `ResolvedChapter` -- only
    `sequence`/`title`/`content` are read, so a specific edition's resolved
    content (see api/utils/edition_resolver.py) works here unchanged.
    """
    if not chapter.content:
        print(f"Skipping chapter '{chapter.title}' - no content")
        return None

    try:
        xhtml_content = _markdown_to_xhtml(chapter.content)
    except ValueError as e:
        print(f"Skipping chapter '{chapter.title}' due to error: {e}")
        return None

    # Check if content is valid
    if not xhtml_content.strip():
        print(f"Skipping chapter '{chapter.title}' due to empty XHTML content.")
        return None

    # Create a filename-safe version of the title
    safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in chapter.title)
    safe_title = re.sub(r"-+", "-", safe_title).strip("-").lower()
    filename = f"{chapter.sequence:02d}-{safe_title}.xhtml"

    epub_chapter = epub.EpubHtml(title=chapter.title, file_name=filename, lang="en")
    epub_chapter.content = xhtml_content
    epub_chapter.add_item(style)  # Add stylesheet to chapter

    # Add the chapter to the EPUB
    _ = book_epub.add_item(epub_chapter)
    return epub_chapter


def _add_cover_image(book_epub: epub.EpubBook, cover_path: Path) -> bool:
    """Add the cover image to the EPUB if available."""
    if not cover_path.exists():
        print(f"Cover image not found at {cover_path}, continuing without it.")
        return False

    with cover_path.open("rb") as img_file:
        cover_content = img_file.read()

    # Detect image type from extension
    ext = cover_path.suffix.lower()
    media_type_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    media_type = media_type_map.get(ext, "image/png")

    # Add the image as a regular item with id 'cover-img'
    cover_image = epub.EpubItem(
        uid="cover-img",
        file_name=f"Images/cover{ext}",
        media_type=media_type,
        content=cover_content,
    )
    _ = book_epub.add_item(cover_image)

    # Create cover HTML with proper styling
    cover_html = f"""<?xml version='1.0' encoding='utf-8'?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
  <head>
    <title>Cover</title>
    <style type="text/css">
      body {{ margin: 0; padding: 0; text-align: center; }}
      img {{ max-width: 100%; height: 100vh; margin: 0; padding: 0; }}
    </style>
  </head>
  <body>
    <div class="cover"><img src="Images/cover{ext}" alt="Cover"/></div>
  </body>
</html>"""

    # Add the cover HTML as a separate item
    cover_item = epub.EpubItem(
        uid="cover", file_name="cover.xhtml", media_type="application/xhtml+xml", content=cover_html
    )
    _ = book_epub.add_item(cover_item)

    # Add required metadata with attributes
    book_epub.add_metadata("OPF", "meta", "", {"name": "cover", "content": "cover-img"})

    print("Cover image added successfully")
    return True


def _create_act_separator_content(act: Act | ResolvedAct, act_number: int) -> str:
    """Create the HTML content for an act separator page."""
    title = html.escape(act.title) if act.title else f"Act {act_number}"

    description_html = ""
    if act.description:
        description_html = f'<p class="act-description">{html.escape(act.description)}</p>'

    return f"""<div class="act-separator">
    <h1>{title}</h1>
    {description_html}
</div>"""


def _add_act_separator_to_epub(
    book_epub: epub.EpubBook, act: Act | ResolvedAct, act_number: int, style: epub.EpubItem
) -> epub.EpubHtml:
    """Add an act separator page to the EPUB book.

    Accepts either a live `Act` or a `ResolvedAct` -- only `title`/
    `description` are read here (`starts_at_chapter` is used by the caller
    to build the act-boundary lookup before this is called).
    """
    content = _create_act_separator_content(act, act_number)

    # Create a filename-safe version of the title
    safe_title = act.title if act.title else f"Act {act_number}"
    safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in safe_title)
    safe_title = re.sub(r"-+", "-", safe_title).strip("-").lower()
    filename = f"act-{act_number:02d}-{safe_title}.xhtml"

    epub_act = epub.EpubHtml(
        title=act.title if act.title else f"Act {act_number}",
        file_name=filename,
        lang="en",
    )
    epub_act.content = content
    epub_act.add_item(style)

    _ = book_epub.add_item(epub_act)
    return epub_act


def _set_metadata(
    book_epub: epub.EpubBook, book: Book, series: Series | None, synopsis: str | None
) -> None:
    """Set the book's metadata.

    `synopsis` is explicit (rather than reading `book.synopsis`) for the
    same reason as `_create_title_page`.
    """
    # Set identifier - use book ID for now
    identifier = f"novel-codex-book-{book.id}"
    book_epub.set_identifier(identifier)

    # Set title
    book_epub.set_title(book.title)

    # Set language
    book_epub.set_language("en")

    # Set creator
    if _author_name():
        book_epub.add_author(_author_name())

    # Add series metadata if available (skip "Standalone" series and unnumbered books)
    if series and book.series_number and series.title.lower() != "standalone":
        book_epub.add_metadata(
            None, "meta", series.title, {"property": "belongs-to-collection", "id": "series01"}
        )
        book_epub.add_metadata(
            None, "meta", "series", {"refines": "#series01", "property": "collection-type"}
        )
        book_epub.add_metadata(
            None,
            "meta",
            str(book.series_number),
            {"refines": "#series01", "property": "group-position"},
        )

    # Add synopsis as description if available (standard Dublin Core element;
    # `meta property="description"` is not a defined EPUB3 vocabulary term and
    # fails validation, e.g. Kobo's ingest check)
    if synopsis:
        book_epub.add_metadata("DC", "description", synopsis)

    # Add ISBN if available. EPUB3's package schema only permits an `id`
    # attribute on `dc:identifier` (the EPUB2-era `opf:scheme` attribute is
    # no longer valid and fails validation), so the scheme is embedded in the
    # value itself as a URN prefix, per the standard EPUB3 convention.
    if book.isbn:
        book_epub.add_metadata("DC", "identifier", f"urn:isbn:{book.isbn}", {"id": "isbn"})

    # Add ASIN if available (same URN-prefix pattern as ISBN above)
    if book.asin:
        book_epub.add_metadata("DC", "identifier", f"urn:asin:{book.asin}", {"id": "asin"})

    # Add Goodreads ID if available
    if book.goodreads_id:
        book_epub.add_metadata(
            "DC", "identifier", f"urn:goodreads:{book.goodreads_id}", {"id": "goodreads-id"}
        )

    # Add published date if available
    if book.published_date:
        pub_date_str = book.published_date.strftime("%Y-%m-%d")
        book_epub.add_metadata("DC", "date", pub_date_str)

    # Note: dcterms:modified is not set here -- ebooklib's EpubWriter always
    # writes its own `meta property="dcterms:modified"` element, and adding a
    # second one here produces a duplicate that fails EPUB validation (the
    # spec requires it to occur exactly once). The write time is passed via
    # the `mtime` option to write_epub() instead.


def _resolve_live_chapters_and_acts(db: Session, book: Book) -> tuple[list[Chapter], list[Act]]:
    """The book's current, live chapters/acts -- the default data source for
    generate_epub_from_book, extracted so a specific edition's resolved
    chapters/acts (see api/utils/edition_resolver.py) can be substituted
    without duplicating this query.
    """
    chapters = db.query(Chapter).filter(Chapter.book_id == book.id).order_by(Chapter.sequence).all()
    acts = db.query(Act).filter(Act.book_id == book.id).order_by(Act.starts_at_chapter).all()
    return chapters, acts


def generate_epub_from_book(
    db: Session,
    book: Book,
    cover_image_dir: Path | None = None,
    chapters: list[Chapter] | list[ResolvedChapter] | None = None,
    acts: list[Act] | list[ResolvedAct] | None = None,
    edition_label: str | None = None,
) -> io.BytesIO:
    """
    Generate an ePub file from a book in the database.

    Args:
        db: Database session
        book: Book model instance
        cover_image_dir: Optional directory path where cover images are stored
        chapters: Pre-resolved chapters to render, in order. Defaults to the
            book's live chapters when omitted (both existing callers rely on
            this default). Pass a list of `ResolvedChapter` to export a
            specific past edition instead of live content.
        acts: Pre-resolved acts, ordered by `starts_at_chapter`. Same
            live-by-default behaviour as `chapters`.
        edition_label: Shown on the title page when set (e.g. "Second
            Edition" or "Edition 3") -- the only reader-visible record that
            an export corresponds to a specific published edition rather
            than current live content. Omitted for a live/draft export.

    Returns:
        BytesIO object containing the ePub file data

    Raises:
        ValueError: If no valid chapters are found

    Note: title/synopsis/dedication always come from the live `book`
    object, even when exporting a specific past edition -- an edition
    snapshots the manuscript (chapters/acts), not front matter, so a
    synopsis typo fix shows up on every export immediately rather than
    being frozen until the next edition (see the Edition model's
    docstring, api/models/__init__.py, for the incident that prompted
    this).
    """
    # Load related data
    series: Series | None = (
        db.query(Series).filter(Series.id == book.series_id).first() if book.series_id else None
    )
    if chapters is None or acts is None:
        live_chapters, live_acts = _resolve_live_chapters_and_acts(db, book)
        if chapters is None:
            chapters = live_chapters
        if acts is None:
            acts = live_acts

    if not chapters:
        raise ValueError(f"No chapters found for book ID {book.id}")

    synopsis = book.synopsis
    dedication = book.dedication

    # Create the EPUB book object
    epub_book = epub.EpubBook()

    # Set metadata
    _set_metadata(epub_book, book, series, synopsis)

    # Add stylesheet (includes act separator and dedication styles)
    combined_css = DEFAULT_CSS + ACT_SEPARATOR_CSS + DEDICATION_CSS
    style = epub.EpubItem(
        uid="style_default",
        file_name="Styles/style.css",
        media_type="text/css",
        content=combined_css,
    )
    _ = epub_book.add_item(style)

    # Add cover image if available
    has_cover = False
    if book.cover_image:
        # book.cover_image contains path like "uploads/book-covers/xxx.png"
        # Try multiple locations to find the cover
        possible_paths = []

        if cover_image_dir:
            # If custom dir provided, try it as base directory
            possible_paths.append(cover_image_dir / Path(book.cover_image).name)
            possible_paths.append(cover_image_dir / book.cover_image)

        # Also try the path directly (relative to CWD, which is the api folder)
        possible_paths.append(Path(book.cover_image))

        for cover_path in possible_paths:
            if cover_path.exists():
                has_cover = _add_cover_image(epub_book, cover_path)
                break
        else:
            print(f"Cover image not found for '{book.title}' in any location")

    # Create and add title page
    title_page_content = _create_title_page(book, series, synopsis, edition_label)
    title_page = epub.EpubHtml(
        uid="title-page",
        title="Title Page",
        file_name="title_page.xhtml",
        content=title_page_content,
        lang="en",
    )
    title_page.add_item(style)
    _ = epub_book.add_item(title_page)

    # Create and add an optional dedication page, right after the title page
    front_matter: list[epub.EpubHtml] = [title_page]
    if dedication and dedication.strip():
        dedication_page = epub.EpubHtml(
            uid="dedication-page",
            title="Dedication",
            file_name="dedication.xhtml",
            content=_create_dedication_page(dedication),
            lang="en",
        )
        dedication_page.add_item(style)
        _ = epub_book.add_item(dedication_page)
        front_matter.append(dedication_page)

    # Build act lookup: chapter_sequence -> (act, act_number)
    # Acts are ordered by starts_at_chapter, so we can assign sequential numbers
    act_starts: dict[int, tuple[Act, int]] = {}
    for act_number, act in enumerate(acts, start=1):
        if act.starts_at_chapter:
            act_starts[act.starts_at_chapter] = (act, act_number)

    # Process chapters with act separators
    toc: list[epub.Link] = []
    spine: list[epub.EpubHtml] = []
    valid_chapters = 0

    for chapter in chapters:
        # Check if this chapter starts a new act
        if chapter.sequence in act_starts:
            act, act_number = act_starts[chapter.sequence]
            print(f"Adding act separator: {act.title or f'Act {act_number}'}")
            epub_act = _add_act_separator_to_epub(epub_book, act, act_number, style)
            toc.append(epub.Link(epub_act.file_name, act.title or f"Act {act_number}", epub_act.id))
            spine.append(epub_act)

        print(f"Processing chapter: {chapter.title}")

        epub_chapter: EpubHtml | None = _add_chapter_to_epub(epub_book, chapter, style)

        if epub_chapter:
            toc.append(epub.Link(epub_chapter.file_name, chapter.title, epub_chapter.id))
            spine.append(epub_chapter)
            valid_chapters += 1

    if valid_chapters == 0:
        raise ValueError("No valid chapters were found to add to the EPUB.")

    # Add navigation files
    nav = epub.EpubNav()
    nav.add_item(style)
    _ = epub_book.add_item(nav)
    _ = epub_book.add_item(epub.EpubNcx())

    # Add Table of Contents
    epub_book.toc = toc

    # Build spine with cover, front matter, nav and content
    if has_cover:
        epub_book.spine = ["cover"] + front_matter + ["nav"] + spine
    else:
        epub_book.spine = front_matter + ["nav"] + spine

    # Write EPUB to BytesIO. `mtime` drives ebooklib's own dcterms:modified
    # meta element (see _set_metadata for why we don't set that ourselves).
    epub_bytes = io.BytesIO()
    _ = epub.write_epub(epub_bytes, epub_book, {"mtime": datetime.now(UTC)})
    _ = epub_bytes.seek(0)  # Reset to beginning for reading

    print(f"EPUB for '{book.title}' has been successfully generated.")
    return epub_bytes
