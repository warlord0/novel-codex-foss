"""Tests for GET /books/{book_id}/editions/{edition_id}/export-epub (docs/
architecture/edition-control-proposal.md, Bite 5) -- re-exporting a book
exactly as it stood at a past edition, even if it's since moved on.

Note: the store_chapter_history trigger is raw SQL applied by an Alembic
migration, not by Base.metadata.create_all -- it doesn't exist in the test
DB (same caveat documented in test_chapters.py). Tests that need a "chapter
edited after the edition" scenario insert the ChapterHistory row by hand,
simulating exactly what the trigger would have captured, same as
test_edition_resolver.py.
"""

import zipfile

from models import Chapter, ChapterHistory, Edition, EditionChapter


def _make_edition_with_chapter(db_session, book, *, chapter_content: str) -> Edition:
    chapter = Chapter(book_id=book.id, sequence=1, title="Chapter One", content=chapter_content)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()

    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Chapter One"
        )
    )
    db_session.commit()
    return edition


def _epub_text(response) -> str:
    import io

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return "".join(
            archive.read(name).decode("utf-8", errors="ignore") for name in archive.namelist()
        )


def test_export_edition_epub_returns_edition_content(client, db_session, sample_book):
    edition = _make_edition_with_chapter(db_session, sample_book, chapter_content="Edition text.")

    response = client.get(f"/api/v1/books/{sample_book.id}/editions/{edition.id}/export-epub")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/epub+zip"
    assert f"edition-{edition.edition_number}" in response.headers["content-disposition"]
    assert "Edition text" in _epub_text(response)


def test_export_edition_epub_ignores_later_live_edits(client, db_session, sample_book):
    """The whole point of this endpoint: content must reflect the edition,
    not whatever the chapter has been changed to since."""
    edition = _make_edition_with_chapter(
        db_session, sample_book, chapter_content="Content at edition time."
    )

    chapter = db_session.query(Chapter).filter_by(book_id=sample_book.id).one()
    # Simulates the store_chapter_history trigger's pre-edit snapshot (the
    # test DB has no real trigger -- see module docstring).
    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=chapter.sequence,
            title=chapter.title,
            content=chapter.content,
            word_count=chapter.word_count,
        )
    )
    chapter.content = "Content edited after the edition."
    db_session.commit()

    response = client.get(f"/api/v1/books/{sample_book.id}/editions/{edition.id}/export-epub")

    assert response.status_code == 200
    text = _epub_text(response)
    assert "Content at edition time" in text
    assert "edited after the edition" not in text


def test_export_edition_epub_book_not_found(client):
    response = client.get("/api/v1/books/999999/editions/1/export-epub")
    assert response.status_code == 404


def test_export_edition_epub_edition_not_found(client, sample_book):
    response = client.get(f"/api/v1/books/{sample_book.id}/editions/999999/export-epub")
    assert response.status_code == 404


def test_export_edition_epub_edition_belongs_to_different_book(client, db_session, sample_project):
    """An edition ID that exists but belongs to a different book must 404,
    not silently export the wrong book's edition."""
    from models import Book

    book_a = Book(title="Book A", project_id=sample_project.id)
    book_b = Book(title="Book B", project_id=sample_project.id)
    db_session.add_all([book_a, book_b])
    db_session.commit()

    edition_a = _make_edition_with_chapter(db_session, book_a, chapter_content="Book A content.")

    response = client.get(f"/api/v1/books/{book_b.id}/editions/{edition_a.id}/export-epub")
    assert response.status_code == 404


def test_export_edition_epub_no_chapters(client, db_session, sample_book):
    """An edition with an empty manifest hits the same empty-chapters
    guard as a live export."""
    edition = Edition(book_id=sample_book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()

    response = client.get(f"/api/v1/books/{sample_book.id}/editions/{edition.id}/export-epub")
    assert response.status_code == 400
