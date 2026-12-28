"""Tests for SQLAlchemy ORM models (api/models/__init__.py).

Covers:
- _utcnow() timestamp helper
- FK constant values match actual table/column names
- Model instantiation and table names
- created_at / updated_at defaults are set by the ORM
- Relationships and cascades work via the test DB session
- ALL_DELETE_ORPHAN and LORE_FOLDERS_ID constants
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import datetime

import models
import pytest
from models import (
    ALL_DELETE_ORPHAN,
    BOOKS_ID,
    CHAPTERS_ID,
    CHARACTERS_ID,
    LORE_FOLDERS_ID,
    PROJECTS_ID,
    SERIES_ID,
    TAGS_ID,
    _utcnow,
)
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

# ── _utcnow helper ─────────────────────────────────────────────────────────────


def test_utcnow_returns_datetime():
    result = _utcnow()
    assert isinstance(result, datetime)


def test_utcnow_is_utc():
    result = _utcnow()
    # Should be timezone-aware UTC or a naive datetime very close to utcnow
    if result.tzinfo is not None:
        assert result.tzinfo.utcoffset(result).total_seconds() == 0
    else:
        # Naive datetime — just check it's recent (within 5 seconds)
        diff = abs((datetime.now() - result).total_seconds())
        assert diff < 5


def test_utcnow_is_fresh_each_call():
    """Each call should produce a distinct (or at least non-earlier) timestamp."""
    t1 = _utcnow()
    t2 = _utcnow()
    assert t2 >= t1


# ── FK constant values ─────────────────────────────────────────────────────────


def test_fk_constant_projects_id():
    assert PROJECTS_ID == "projects.id"


def test_fk_constant_books_id():
    assert BOOKS_ID == "books.id"


def test_fk_constant_chapters_id():
    assert CHAPTERS_ID == "chapters.id"


def test_fk_constant_characters_id():
    assert CHARACTERS_ID == "characters.id"


def test_fk_constant_tags_id():
    assert TAGS_ID == "tags.id"


def test_fk_constant_series_id():
    assert SERIES_ID == "series.id"


def test_fk_constant_lore_folders_id():
    assert LORE_FOLDERS_ID == "lore_folders.id"


def test_all_delete_orphan_constant():
    assert ALL_DELETE_ORPHAN == "all, delete-orphan"


# ── Table names ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "model_cls, expected_table",
    [
        (models.Project, "projects"),
        (models.Series, "series"),
        (models.Book, "books"),
        (models.Act, "acts"),
        (models.Chapter, "chapters"),
        (models.Character, "characters"),
        (models.BookCharacter, "book_characters"),
        (models.ChapterCharacter, "chapter_characters"),
        (models.Tag, "tags"),
        (models.TagBook, "tag_books"),
        (models.TagChapter, "tag_chapters"),
        (models.TagCharacter, "tag_characters"),
        (models.TagSeries, "tag_series"),
        (models.ChapterHistory, "chapter_history"),
        (models.CharacterHistory, "character_history"),
        (models.LoreFolder, "lore_folders"),
        (models.LoreDocument, "lore_documents"),
        (models.Edition, "editions"),
        (models.EditionChapter, "edition_chapters"),
        (models.EditionAct, "edition_acts"),
    ],
)
def test_table_names(model_cls, expected_table):
    assert model_cls.__tablename__ == expected_table


# ── FK constants match table schema ───────────────────────────────────────────


def test_fk_constants_match_schema(db_engine):
    """Verify FK target tables/columns actually exist in the test schema."""
    insp = inspect(db_engine)
    table_names = insp.get_table_names()

    for _constant, (table, column) in {
        PROJECTS_ID: ("projects", "id"),
        BOOKS_ID: ("books", "id"),
        CHAPTERS_ID: ("chapters", "id"),
        CHARACTERS_ID: ("characters", "id"),
        TAGS_ID: ("tags", "id"),
        SERIES_ID: ("series", "id"),
        LORE_FOLDERS_ID: ("lore_folders", "id"),
    }.items():
        assert table in table_names, f"Table '{table}' not found in schema"
        col_names = [c["name"] for c in insp.get_columns(table)]
        assert column in col_names, f"Column '{column}' not found in table '{table}'"


# ── Model instantiation ────────────────────────────────────────────────────────


def test_project_instantiation():
    p = models.Project(title="Test", description="desc")
    assert p.title == "Test"
    assert p.description == "desc"


def test_book_column_defaults_after_insert(db_session):
    """SQLAlchemy mapped_column defaults are applied at INSERT, not at construction."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    b = models.Book(title="My Book", project_id=project.id)
    db_session.add(b)
    db_session.commit()
    db_session.refresh(b)

    assert b.cover_x == 50.0
    assert b.cover_y == 50.0
    assert b.cover_zoom == 1.0
    assert b.publish_to_web is False
    assert b.word_count == 0


def test_character_column_defaults_after_insert(db_session):
    """SQLAlchemy mapped_column defaults are applied at INSERT, not at construction."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    c = models.Character(name="Alice", project_id=project.id)
    db_session.add(c)
    db_session.commit()
    db_session.refresh(c)

    assert c.portrait_x == 50.0
    assert c.portrait_y == 20.0
    assert c.portrait_zoom == 1.0
    assert c.skip_in_character_finder is False
    assert c.is_favourite is False


def test_chapter_column_defaults_after_insert(db_session):
    """word_count defaults to 0 after INSERT."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    db_session.add(book)
    db_session.commit()

    ch = models.Chapter(sequence=1, title="Prologue", book_id=book.id)
    db_session.add(ch)
    db_session.commit()
    db_session.refresh(ch)

    assert ch.word_count == 0


def test_lore_folder_position_default_after_insert(db_session):
    """position defaults to 0 after INSERT."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    folder = models.LoreFolder(name="Magic", project_id=project.id)
    db_session.add(folder)
    db_session.commit()
    db_session.refresh(folder)

    assert folder.position == 0


def test_lore_document_position_default_after_insert(db_session):
    """position defaults to 0 after INSERT."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    doc = models.LoreDocument(title="History", project_id=project.id)
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    assert doc.position == 0


# ── Timestamp defaults via DB session ─────────────────────────────────────────


def test_project_created_at_set_on_commit(db_session):
    project = models.Project(title="Timestamp Test")
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    assert project.created_at is not None
    assert isinstance(project.created_at, datetime)


def test_book_timestamps_set_on_commit(db_session):
    project = models.Project(title="Parent Project")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="Timed Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    assert book.created_at is not None
    assert book.updated_at is not None


def test_chapter_timestamps_set_on_commit(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    db_session.add(book)
    db_session.commit()

    chapter = models.Chapter(sequence=1, title="Ch1", book_id=book.id)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    assert chapter.created_at is not None
    assert chapter.updated_at is not None


def test_character_timestamps_set_on_commit(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    char = models.Character(name="Hero", project_id=project.id)
    db_session.add(char)
    db_session.commit()
    db_session.refresh(char)

    assert char.created_at is not None
    assert char.updated_at is not None


def test_lore_folder_timestamps_set_on_commit(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    folder = models.LoreFolder(name="World", project_id=project.id)
    db_session.add(folder)
    db_session.commit()
    db_session.refresh(folder)

    assert folder.created_at is not None
    assert folder.updated_at is not None


# ── Relationships ──────────────────────────────────────────────────────────────


def test_book_belongs_to_project(db_session):
    project = models.Project(title="My Project")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="My Book", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    assert book.project.title == "My Project"


def test_character_belongs_to_project(db_session):
    project = models.Project(title="My Project")
    db_session.add(project)
    db_session.commit()

    char = models.Character(name="Villain", project_id=project.id)
    db_session.add(char)
    db_session.commit()
    db_session.refresh(char)

    assert char.project.title == "My Project"


def test_chapter_belongs_to_book(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    db_session.add(book)
    db_session.commit()

    chapter = models.Chapter(sequence=1, title="Opening", book_id=book.id)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    assert chapter.book.title == "B"


def test_book_character_link(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    char = models.Character(name="Alice", project_id=project.id)
    db_session.add_all([book, char])
    db_session.commit()

    link = models.BookCharacter(book_id=book.id, character_id=char.id, role="protagonist")
    db_session.add(link)
    db_session.commit()
    db_session.refresh(link)

    assert link.book.title == "B"
    assert link.character.name == "Alice"
    assert link.role == "protagonist"


def test_lore_folder_subfolder_relationship(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    root = models.LoreFolder(name="Root", project_id=project.id)
    db_session.add(root)
    db_session.commit()

    sub = models.LoreFolder(name="Sub", project_id=project.id, parent_folder_id=root.id)
    db_session.add(sub)
    db_session.commit()
    db_session.refresh(root)

    assert len(root.subfolders) == 1
    assert root.subfolders[0].name == "Sub"


def test_lore_document_belongs_to_folder(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    folder = models.LoreFolder(name="History", project_id=project.id)
    db_session.add(folder)
    db_session.commit()

    doc = models.LoreDocument(title="Ancient Wars", project_id=project.id, folder_id=folder.id)
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(folder)

    assert len(folder.documents) == 1
    assert folder.documents[0].title == "Ancient Wars"


def test_tag_link_to_book(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    tag = models.Tag(name="Fantasy", project_id=project.id, color="#aabbcc")
    db_session.add_all([book, tag])
    db_session.commit()

    tag_book = models.TagBook(tag_id=tag.id, book_id=book.id)
    db_session.add(tag_book)
    db_session.commit()
    db_session.refresh(tag_book)

    assert tag_book.tag.name == "Fantasy"
    assert tag_book.book.title == "B"


# ── Cascade delete ─────────────────────────────────────────────────────────────


def test_book_character_cascade_deleted_with_book(db_session):
    """Deleting a book should cascade-delete its BookCharacter links."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    char = models.Character(name="Alice", project_id=project.id)
    db_session.add_all([book, char])
    db_session.commit()

    link = models.BookCharacter(book_id=book.id, character_id=char.id)
    db_session.add(link)
    db_session.commit()
    link_id = link.id

    db_session.delete(book)
    db_session.commit()

    deleted = db_session.query(models.BookCharacter).filter_by(id=link_id).first()
    assert deleted is None


def test_lore_subfolder_cascade_deleted_with_parent(db_session):
    """Deleting a parent LoreFolder should cascade-delete subfolders."""
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    root = models.LoreFolder(name="Root", project_id=project.id)
    db_session.add(root)
    db_session.commit()

    sub = models.LoreFolder(name="Sub", project_id=project.id, parent_folder_id=root.id)
    db_session.add(sub)
    db_session.commit()
    sub_id = sub.id

    db_session.delete(root)
    db_session.commit()

    deleted = db_session.query(models.LoreFolder).filter_by(id=sub_id).first()
    assert deleted is None


# ── History models ─────────────────────────────────────────────────────────────


def test_chapter_history_instantiation():
    hist = models.ChapterHistory(
        chapter_id=1,
        sequence=1,
        title="Old Chapter",
        content="Once upon a time...",
        word_count=4,
    )
    assert hist.title == "Old Chapter"
    assert hist.word_count == 4


def test_character_history_instantiation():
    hist = models.CharacterHistory(
        character_id=1,
        name="Old Name",
        aliases="Nick",
        description="Historical description",
    )
    assert hist.name == "Old Name"
    assert hist.aliases == "Nick"


def test_chapter_history_timestamps_on_commit(db_session):
    hist = models.ChapterHistory(
        chapter_id=999,
        sequence=1,
        title="Snapshot",
        content="...",
        word_count=1,
    )
    db_session.add(hist)
    db_session.commit()
    db_session.refresh(hist)

    assert hist.history_created_at is not None


# ── Edition models ─────────────────────────────────────────────────────────────


def _make_project_and_book(db_session):
    project = models.Project(title="P")
    db_session.add(project)
    db_session.commit()

    book = models.Book(title="B", project_id=project.id)
    db_session.add(book)
    db_session.commit()
    return project, book


def test_edition_instantiation():
    edition = models.Edition(book_id=1, edition_number=1, label="First Edition")
    assert edition.book_id == 1
    assert edition.edition_number == 1
    assert edition.label == "First Edition"


def test_edition_unique_book_and_number(db_session):
    """A book can't have two editions with the same edition_number."""
    _, book = _make_project_and_book(db_session)

    db_session.add(models.Edition(book_id=book.id, edition_number=1))
    db_session.commit()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(models.Edition(book_id=book.id, edition_number=1))
            db_session.flush()


def test_edition_same_number_different_books_allowed(db_session):
    """edition_number is only unique per-book, not globally."""
    project, book_a = _make_project_and_book(db_session)
    book_b = models.Book(title="B2", project_id=project.id)
    db_session.add(book_b)
    db_session.commit()

    db_session.add(models.Edition(book_id=book_a.id, edition_number=1))
    db_session.add(models.Edition(book_id=book_b.id, edition_number=1))
    db_session.commit()  # should not raise

    assert db_session.query(models.Edition).count() == 2


def test_edition_cascade_deleted_with_book(db_session):
    """Deleting a book should cascade-delete its editions."""
    _, book = _make_project_and_book(db_session)

    edition = models.Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()
    edition_id = edition.id

    db_session.delete(book)
    db_session.commit()

    deleted = db_session.query(models.Edition).filter_by(id=edition_id).first()
    assert deleted is None


def test_edition_chapters_and_acts_cascade_deleted_with_edition(db_session):
    """Deleting an edition should cascade-delete its manifest rows."""
    _, book = _make_project_and_book(db_session)

    edition = models.Edition(book_id=book.id, edition_number=1)
    db_session.add(edition)
    db_session.commit()

    ed_chapter = models.EditionChapter(
        edition_id=edition.id, chapter_id=42, sequence=1, title="Chapter One"
    )
    ed_act = models.EditionAct(edition_id=edition.id, sequence=1, starts_at_chapter=1)
    db_session.add_all([ed_chapter, ed_act])
    db_session.commit()
    ed_chapter_id, ed_act_id = ed_chapter.id, ed_act.id

    db_session.delete(edition)
    db_session.commit()

    assert db_session.query(models.EditionChapter).filter_by(id=ed_chapter_id).first() is None
    assert db_session.query(models.EditionAct).filter_by(id=ed_act_id).first() is None


def test_edition_chapter_has_no_content_column():
    """edition_chapters is a manifest, not a content copy -- confirmed structurally."""
    columns = {c.name for c in models.EditionChapter.__table__.columns}
    assert "content" not in columns
