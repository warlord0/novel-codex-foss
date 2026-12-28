"""Tests for EPUB generation helpers."""

import zipfile

import pytest
from models import Book, Chapter, Project
from utils.epub_generator import (
    ResolvedAct,
    ResolvedChapter,
    _create_dedication_page,
    generate_epub_from_book,
)


def test_dedication_page_renders_markdown():
    content = _create_dedication_page("For my mother.\n\n*In loving memory.*")

    assert '<div class="dedication">' in content
    assert "<p>For my mother.</p>" in content
    assert "<em>In loving memory.</em>" in content


def test_dedication_page_handles_missing_dedication():
    content = _create_dedication_page("")

    assert content == '<div class="dedication">\n\n</div>'


# ── generate_epub_from_book: additive refactor (Bite 4) ────────────────────────
#
# These cover the optional chapters/acts parameters (for exporting a
# specific past edition's frozen manuscript). Front matter (title/
# synopsis/dedication) has no override parameter at all -- it always
# comes from the live `book` object, even for a past edition, since an
# edition snapshots the manuscript, not marketing copy. The acceptance bar
# for the refactor is zero behavior change on the default (no chapters/
# acts passed) path.


def _epub_text(epub_bytes) -> str:
    """Concatenate every file inside the generated EPUB (a zip archive) as
    text, for substring assertions -- good enough here since we only need
    to confirm specific strings (chapter content, synopsis text) made it
    into the archive somewhere, not to parse full EPUB/XHTML structure.
    """
    with zipfile.ZipFile(epub_bytes) as archive:
        return "".join(
            archive.read(name).decode("utf-8", errors="ignore") for name in archive.namelist()
        )


def test_generate_epub_default_path_uses_live_chapters(db_session):
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Live Book", project_id=project.id, synopsis="Live synopsis.")
    db_session.add(book)
    db_session.commit()

    chapter = Chapter(book_id=book.id, sequence=1, title="Chapter One", content="Live content.")
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(book)

    result = generate_epub_from_book(db_session, book)

    text = _epub_text(result)
    assert "Live content" in text
    assert "Live synopsis" in text


def test_generate_epub_with_resolved_chapters_overrides_live_content(db_session):
    """Passing an explicit `chapters` list (as an edition export would) is
    rendered instead of live content, without touching the live rows."""
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Live Book", project_id=project.id, synopsis="Live synopsis.")
    db_session.add(book)
    db_session.commit()

    # A live chapter exists but is deliberately NOT passed to the generator.
    chapter = Chapter(book_id=book.id, sequence=1, title="Chapter One", content="Live content.")
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(book)

    resolved = [ResolvedChapter(sequence=1, title="Chapter One", content="Edition content.")]

    result = generate_epub_from_book(db_session, book, chapters=resolved, acts=[])

    text = _epub_text(result)
    assert "Edition content" in text
    assert "Live content" not in text


def test_generate_epub_always_uses_live_synopsis_even_for_a_past_edition(db_session):
    """An edition snapshots the manuscript (chapters/acts), not front
    matter -- exporting a past edition (a resolved `chapters` list) must
    still render the book's *current* synopsis, not some frozen copy.
    Fixes a real incident: fixing a synopsis typo had no effect on
    already-published editions' exports until this was corrected."""
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Book", project_id=project.id, synopsis="Corrected synopsis.")
    db_session.add(book)
    db_session.commit()

    resolved = [ResolvedChapter(sequence=1, title="Ch1", content="Some content.")]

    result = generate_epub_from_book(db_session, book, chapters=resolved, acts=[])

    assert "Corrected synopsis" in _epub_text(result)


def test_generate_epub_with_resolved_acts(db_session):
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    resolved_chapters = [ResolvedChapter(sequence=1, title="Ch1", content="Some content.")]
    resolved_acts = [
        ResolvedAct(sequence=1, title="Act of Fire", description=None, starts_at_chapter=1)
    ]

    result = generate_epub_from_book(
        db_session, book, chapters=resolved_chapters, acts=resolved_acts
    )

    assert "Act of Fire" in _epub_text(result)


def test_generate_epub_no_chapters_raises(db_session):
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Empty Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    with pytest.raises(ValueError, match="No chapters found"):
        generate_epub_from_book(db_session, book)


def test_generate_epub_no_chapters_raises_with_explicit_empty_list(db_session):
    """An explicit empty chapters list (e.g. an edition with none) hits the
    same guard as the live-query default path."""
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Empty Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    with pytest.raises(ValueError, match="No chapters found"):
        generate_epub_from_book(db_session, book, chapters=[], acts=[])


# ── edition_label on the title page ─────────────────────────────────────────
#
# The only reader-visible record that an export corresponds to a specific
# published edition rather than live content -- prompted by a direct
# question ("where does the edition show up in the file?") after the answer
# turned out to be "nowhere."


def test_generate_epub_with_edition_label_shows_on_title_page(db_session):
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    resolved = [ResolvedChapter(sequence=1, title="Ch1", content="Some content.")]

    result = generate_epub_from_book(
        db_session, book, chapters=resolved, acts=[], edition_label="Second Edition"
    )

    assert "Second Edition" in _epub_text(result)


def test_generate_epub_default_path_shows_no_edition_label(db_session):
    """A live/draft export (no edition_label passed) must not claim to be
    any particular edition."""
    project = Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = Book(title="Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()

    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", content="Some content.")
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(book)

    result = generate_epub_from_book(db_session, book)

    assert "Edition" not in _epub_text(result)


@pytest.mark.parametrize("name", ["Jane Roe", ""])
def test_author_comes_from_the_setting(db_session, sample_book, monkeypatch, name):
    monkeypatch.setenv("AUTHOR_NAME", name)
    db_session.add(Chapter(book_id=sample_book.id, sequence=1, title="One", content="Text."))
    db_session.commit()

    data = generate_epub_from_book(db_session, sample_book)

    with zipfile.ZipFile(data) as archive:
        text = "".join(archive.read(n).decode("utf-8", errors="ignore") for n in archive.namelist())
    assert "Paul Green" not in text  # nosec
    assert ("Author: Jane Roe" in text) == bool(name)  # nosec
    assert ("creator" in text) == bool(name)  # nosec


@pytest.mark.parametrize(
    ("license_text", "site", "expect_license", "expect_site"),
    [("", "", "All rights reserved.", False), ("CC0.", "https://x.example/", "CC0.", True)],
)
def test_license_and_website_come_from_settings(
    db_session, sample_book, monkeypatch, license_text, site, expect_license, expect_site
):
    monkeypatch.setenv("BOOK_LICENSE", license_text)
    monkeypatch.setenv("AUTHOR_WEBSITE", site)
    db_session.add(Chapter(book_id=sample_book.id, sequence=1, title="One", content="Text."))
    db_session.commit()

    data = generate_epub_from_book(db_session, sample_book)

    with zipfile.ZipFile(data) as archive:
        text = "".join(archive.read(n).decode("utf-8", errors="ignore") for n in archive.namelist())
    assert expect_license in text  # nosec
    assert ("https://x.example/" in text) == expect_site  # nosec
    assert "realhero.uk" not in text  # nosec
    assert "Creative Commons" not in text  # nosec
