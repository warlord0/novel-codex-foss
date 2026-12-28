"""Tests for export_for_publishing becoming edition-aware (docs/architecture/
edition-control-proposal.md, Bite 8) -- publishing should only ever see a
released, immutable snapshot, never a half-finished live draft.
"""

import json
import zipfile
from pathlib import Path

from models import Book, Chapter, ChapterHistory, Edition, EditionChapter, Series
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from utils.publish_exporter import export_for_publishing, publish_dir


def _make_series_book(db_session, sample_project, *, title: str) -> tuple[Series, Book]:
    series = Series(title=f"{title} Series", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()

    book = Book(
        title=title,
        project_id=sample_project.id,
        series_id=series.id,
        series_number=1,
        publish_to_web=True,
    )
    db_session.add(book)
    db_session.commit()
    return series, book


def _publish_book(db_session, book: Book, *, content: str = "X") -> None:
    """Give a book one chapter and one edition, so export_for_publishing treats
    it as released rather than skipping it."""
    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", content=content)
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1")
    )
    db_session.commit()


def _epub_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return "".join(
            archive.read(name).decode("utf-8", errors="ignore") for name in archive.namelist()
        )


def _book_metadata_files(tmp_path: Path) -> list[Path]:
    """Every metadata.json belonging to a book, excluding each series'
    own metadata.json (same filename, one level up -- distinguished by
    "num", which only book-level metadata has)."""
    return [
        p
        for p in tmp_path.rglob("metadata.json")
        if "num" in json.loads(p.read_text(encoding="utf-8"))
    ]


def test_export_for_publishing_skips_book_with_no_edition(db_session, sample_project, tmp_path):
    _series, book = _make_series_book(db_session, sample_project, title="Draft Only")
    db_session.add(Chapter(book_id=book.id, sequence=1, title="Ch1", content="Draft content."))
    db_session.commit()

    stats = export_for_publishing(db_session, tmp_path)

    assert stats["books_exported"] == 0
    assert not any(tmp_path.rglob("*.epub"))


def test_export_for_publishing_exports_book_with_edition(db_session, sample_project, tmp_path):
    _series, book = _make_series_book(db_session, sample_project, title="Released Book")
    chapter = Chapter(
        book_id=book.id, sequence=1, title="Ch1", content="Released content.", word_count=2
    )
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=2
        )
    )
    db_session.commit()

    stats = export_for_publishing(db_session, tmp_path)

    assert stats["books_exported"] == 1
    epub_files = list(tmp_path.rglob("*.epub"))
    assert len(epub_files) == 1
    assert "Released content" in _epub_text(epub_files[0])


def test_export_for_publishing_freezes_chapters_but_uses_live_synopsis(
    db_session, sample_project, tmp_path
):
    """The manuscript (chapters/acts) is frozen at the edition -- but
    front matter (synopsis/dedication) is always the book's current, live
    text, never a frozen copy. An edition snapshots the prose, not
    marketing copy (fixes a real incident: a synopsis typo fix had no
    effect on already-published editions' exports until this was
    corrected)."""
    _series, book = _make_series_book(db_session, sample_project, title="Changed Since")
    book.synopsis = "Original synopsis."
    chapter = Chapter(
        book_id=book.id, sequence=1, title="Ch1", content="Content at edition time.", word_count=4
    )
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(
            edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1", word_count=4
        )
    )
    db_session.commit()

    # Simulates the store_chapter_history trigger (absent in the test DB --
    # see test_chapters.py's own note on this).
    db_session.add(
        ChapterHistory(
            chapter_id=chapter.id,
            sequence=1,
            title="Ch1",
            content="Content at edition time.",
            word_count=4,
        )
    )
    chapter.content = "Content edited after the edition."
    book.synopsis = "Synopsis edited after the edition."
    db_session.commit()

    export_for_publishing(db_session, tmp_path)

    epub_files = list(tmp_path.rglob("*.epub"))
    assert len(epub_files) == 1
    text = _epub_text(epub_files[0])
    assert "Content at edition time" in text
    assert "Content edited after the edition" not in text  # chapter prose stays frozen
    assert "Synopsis edited after the edition" in text  # front matter is always live

    synopsis_files = list(tmp_path.rglob("synopsis.txt"))
    assert len(synopsis_files) == 1
    assert synopsis_files[0].read_text(encoding="utf-8") == "Synopsis edited after the edition."


def test_export_for_publishing_synopsis_falls_back_to_empty_when_none(
    db_session, sample_project, tmp_path
):
    """book.synopsis is None (never set) -- synopsis.txt falls back to an
    empty file rather than erroring."""
    _series, book = _make_series_book(db_session, sample_project, title="No Synopsis")
    chapter = Chapter(book_id=book.id, sequence=1, title="Ch1", content="X")
    db_session.add(chapter)
    db_session.commit()

    edition = Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(
        EditionChapter(edition_id=edition.id, chapter_id=chapter.id, sequence=1, title="Ch1")
    )
    db_session.commit()

    export_for_publishing(db_session, tmp_path)

    synopsis_files = list(tmp_path.rglob("synopsis.txt"))
    assert len(synopsis_files) == 1
    assert synopsis_files[0].read_text(encoding="utf-8") == ""


def test_export_for_publishing_mixed_eligible_books(db_session, sample_project, tmp_path):
    """One book with an edition, one without -- only the released one
    exports, and stats reflect exactly that."""
    _s1, released = _make_series_book(db_session, sample_project, title="Released")
    ch = Chapter(book_id=released.id, sequence=1, title="Ch1", content="X")
    db_session.add(ch)
    db_session.commit()
    edition = Edition(book_id=released.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    db_session.add(EditionChapter(edition_id=edition.id, chapter_id=ch.id, sequence=1, title="Ch1"))
    db_session.commit()

    _s2, draft_only = _make_series_book(db_session, sample_project, title="Draft")
    db_session.add(Chapter(book_id=draft_only.id, sequence=1, title="Ch1", content="X"))
    db_session.commit()

    stats = export_for_publishing(db_session, tmp_path)

    assert stats["books_exported"] == 1
    assert len(list(tmp_path.rglob("*.epub"))) == 1


# ── Directory naming: slug-only, no series_number collision (real incident:
# two genuinely unordered prequels in the "Origins" series, both
# series_number=0 by design, ended up sharing a directory and metadata's
# "num" field both reading 1 -- `series_number or 1` coerced the explicit 0)


def test_export_for_publishing_two_books_sharing_series_number_export_separately(
    db_session, sample_project, tmp_path
):
    """Two unrelated prequels in the same series, both intentionally
    series_number=0 (no meaningful reading order between them) -- must
    export to two distinct directories, each with its own correct files,
    not overwrite one another."""
    series = Series(title="Origins", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()

    book_a = Book(
        title="Romanov: Shadow of the Motherland",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=0,
        publish_to_web=True,
    )
    book_b = Book(
        title="The Risen Giant",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=0,
        publish_to_web=True,
    )
    db_session.add_all([book_a, book_b])
    db_session.commit()

    _publish_book(db_session, book_a, content="Romanov content.")
    _publish_book(db_session, book_b, content="Risen Giant content.")

    stats = export_for_publishing(db_session, tmp_path)

    assert stats["books_exported"] == 2
    assert stats["errors"] == []

    epub_files = sorted(tmp_path.rglob("*.epub"))
    assert len(epub_files) == 2
    texts = [_epub_text(p) for p in epub_files]
    assert any("Romanov content" in t for t in texts)
    assert any("Risen Giant content" in t for t in texts)

    metadata_files = sorted(_book_metadata_files(tmp_path))
    assert len(metadata_files) == 2
    for path in metadata_files:
        metadata = json.loads(path.read_text(encoding="utf-8"))
        # The real bug: `series_number or 1` silently turned an explicit 0
        # into 1 -- both books' metadata claimed "num": 1 despite neither
        # actually being numbered.
        assert metadata["num"] == 0


def test_export_for_publishing_metadata_num_preserves_explicit_zero(db_session, sample_project, tmp_path):
    """A single book with series_number=0 -- metadata.json's "num" must
    stay 0, not silently become 1."""
    series = Series(title="Solo Series", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()

    book = Book(
        title="Zeroed Book",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=0,
        publish_to_web=True,
    )
    db_session.add(book)
    db_session.commit()
    _publish_book(db_session, book)

    export_for_publishing(db_session, tmp_path)

    metadata_files = _book_metadata_files(tmp_path)
    assert len(metadata_files) == 1
    metadata = json.loads(metadata_files[0].read_text(encoding="utf-8"))
    assert metadata["num"] == 0


def test_export_for_publishing_warns_on_duplicate_title_slug(db_session, sample_project, tmp_path):
    """Two books with the identical title in the same series would still
    collide (same slug) even after the series_number fix -- this must be
    surfaced as a loud warning, not a silent overwrite."""
    series = Series(title="Origins", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()

    book_a = Book(
        title="Duplicate Title",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=0,
        publish_to_web=True,
    )
    book_b = Book(
        title="Duplicate Title",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=0,
        publish_to_web=True,
    )
    db_session.add_all([book_a, book_b])
    db_session.commit()

    _publish_book(db_session, book_a)
    _publish_book(db_session, book_b)

    stats = export_for_publishing(db_session, tmp_path)

    assert len(stats["errors"]) == 1
    assert "share the directory" in stats["errors"][0]


def test_publish_route_writes_only_to_the_configured_folder(
    client, db_session, sample_project, tmp_path, monkeypatch
):
    _series, book = _make_series_book(db_session, sample_project, title="Routed Book")
    _publish_book(db_session, book)
    target = tmp_path / "publish"
    monkeypatch.setenv("PUBLISH_DIR", str(target))

    # A caller-supplied folder is ignored: there is no such parameter any more
    response = client.post("/api/v1/exports/publish", json={"output_dir": str(tmp_path / "evil")})

    assert response.status_code == 200  # nosec
    assert response.json()["output_dir"] == str(target)  # nosec
    assert list(target.rglob("*.epub"))  # nosec
    assert not (tmp_path / "evil").exists()  # nosec


def test_publish_dir_defaults_to_beside_the_database(monkeypatch):
    monkeypatch.delenv("PUBLISH_DIR", raising=False)
    engine = create_engine("sqlite:////data/novel_codex.db")

    with Session(engine) as db:
        assert publish_dir(db) == Path("/data/publish")  # nosec
