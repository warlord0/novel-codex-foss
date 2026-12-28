import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


# ── Timestamp helper ───────────────────────────────────────────────────────────


def _utcnow() -> datetime:
    """Return the current UTC time. Used as a SQLAlchemy column default."""
    return datetime.now(timezone.utc)


# ── Foreign key constants ──────────────────────────────────────────────────────

PROJECTS_ID = "projects.id"
BOOKS_ID = "books.id"
ACTS_ID = "acts.id"
CHAPTERS_ID = "chapters.id"
CHARACTERS_ID = "characters.id"
TAGS_ID = "tags.id"
SERIES_ID = "series.id"
LORE_FOLDERS_ID = "lore_folders.id"
EDITIONS_ID = "editions.id"

# Cascade constant
ALL_DELETE_ORPHAN = "all, delete-orphan"


# ── Project ────────────────────────────────────────────────────────────────────


class Project(Base):
    __tablename__: str = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    books: Mapped[list["Book"]] = relationship("Book", back_populates="project")
    series: Mapped[list["Series"]] = relationship("Series", back_populates="project")
    characters: Mapped[list["Character"]] = relationship("Character", back_populates="project")
    tags: Mapped[list["Tag"]] = relationship("Tag", back_populates="project")
    lore_folders: Mapped[list["LoreFolder"]] = relationship("LoreFolder", back_populates="project")
    lore_documents: Mapped[list["LoreDocument"]] = relationship(
        "LoreDocument", back_populates="project"
    )


# ── Series ─────────────────────────────────────────────────────────────────────


class Series(Base):
    __tablename__: str = "series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID))
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cover_image: Mapped[str | None] = mapped_column(String, nullable=True)
    genres: Mapped[str | None] = mapped_column(String, nullable=True)  # Comma-separated list
    rating: Mapped[str | None] = mapped_column(
        String, nullable=True
    )  # e.g., "12+", "18+", "General"
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="series")
    books: Mapped[list["Book"]] = relationship("Book", back_populates="series")
    tag_links: Mapped[list["TagSeries"]] = relationship(
        "TagSeries", back_populates="series", cascade=ALL_DELETE_ORPHAN
    )


# ── Book ───────────────────────────────────────────────────────────────────────


class Book(Base):
    __tablename__: str = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID))
    series_id: Mapped[int | None] = mapped_column(Integer, ForeignKey(SERIES_ID), nullable=True)
    series_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    synopsis: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedication: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_image: Mapped[str | None] = mapped_column(String, nullable=True)
    cover_image_thumbnail: Mapped[str | None] = mapped_column(String, nullable=True)
    cover_x: Mapped[float] = mapped_column(Float, default=50.0)
    cover_y: Mapped[float] = mapped_column(Float, default=50.0)
    cover_zoom: Mapped[float] = mapped_column(Float, default=1.0)
    word_count: Mapped[int] = mapped_column(Integer, default=0)

    # Metadata fields
    asin: Mapped[str | None] = mapped_column(String, nullable=True)
    isbn: Mapped[str | None] = mapped_column(String, nullable=True)
    goodreads_id: Mapped[str | None] = mapped_column(String, nullable=True)
    published_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    publish_to_web: Mapped[bool] = mapped_column(Boolean, default=False)
    age_rating: Mapped[str | None] = mapped_column(
        String, nullable=True
    )  # e.g., "0-2", "3-5", "6-8", "9-12", "13-17", "18+"
    genres: Mapped[str | None] = mapped_column(Text, nullable=True)  # Comma-separated

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="books")
    series: Mapped["Series | None"] = relationship("Series", back_populates="books")
    acts: Mapped[list["Act"]] = relationship(
        "Act", back_populates="book", cascade=ALL_DELETE_ORPHAN
    )
    chapters: Mapped[list["Chapter"]] = relationship("Chapter", back_populates="book")
    # Many-to-many with characters through BookCharacter
    character_links: Mapped[list["BookCharacter"]] = relationship(
        "BookCharacter", back_populates="book", cascade=ALL_DELETE_ORPHAN
    )
    tag_links: Mapped[list["TagBook"]] = relationship(
        "TagBook", back_populates="book", cascade=ALL_DELETE_ORPHAN
    )
    editions: Mapped[list["Edition"]] = relationship(
        "Edition", back_populates="book", cascade=ALL_DELETE_ORPHAN
    )


# ── Act ────────────────────────────────────────────────────────────────────────


class Act(Base):
    __tablename__: str = "acts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey(BOOKS_ID), nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at_chapter: Mapped[int] = mapped_column(
        Integer, nullable=False
    )  # Chapter sequence where act begins
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    book: Mapped["Book"] = relationship("Book", back_populates="acts")


# ── Chapter ────────────────────────────────────────────────────────────────────


class Chapter(Base):
    __tablename__: str = "chapters"
    # IDs must never be reused: chapter_history and edition_chapters keep
    # referring to deleted chapters by ID.
    __table_args__: dict[str, bool] = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey(BOOKS_ID))
    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    book: Mapped["Book"] = relationship("Book", back_populates="chapters")
    chapter_character_links: Mapped[list["ChapterCharacter"]] = relationship(
        "ChapterCharacter", back_populates="chapter", cascade=ALL_DELETE_ORPHAN
    )
    tag_links: Mapped[list["TagChapter"]] = relationship(
        "TagChapter", back_populates="chapter", cascade=ALL_DELETE_ORPHAN
    )


# ── Character ──────────────────────────────────────────────────────────────────


class Character(Base):
    __tablename__: str = "characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID))
    name: Mapped[str] = mapped_column(String, nullable=False)
    aliases: Mapped[str | None] = mapped_column(String, nullable=True)
    description: Mapped[str | None] = mapped_column(Text)
    skip_in_character_finder: Mapped[bool] = mapped_column(Boolean, default=False)
    is_favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    portrait_image: Mapped[str | None] = mapped_column(String, nullable=True)
    portrait_x: Mapped[float] = mapped_column(Float, default=50.0)
    portrait_y: Mapped[float] = mapped_column(Float, default=20.0)
    portrait_zoom: Mapped[float] = mapped_column(Float, default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="characters")
    chapter_character_links: Mapped[list["ChapterCharacter"]] = relationship(
        "ChapterCharacter", back_populates="character"
    )
    # Many-to-many with books through BookCharacter
    book_links: Mapped[list["BookCharacter"]] = relationship(
        "BookCharacter", back_populates="character", cascade=ALL_DELETE_ORPHAN
    )
    tag_links: Mapped[list["TagCharacter"]] = relationship(
        "TagCharacter", back_populates="character", cascade=ALL_DELETE_ORPHAN
    )


# ── BookCharacter (Book ↔ Character join) ──────────────────────────────────────


class BookCharacter(Base):
    """Links characters to books they appear in."""

    __tablename__: str = "book_characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey(BOOKS_ID), nullable=False)
    character_id: Mapped[int] = mapped_column(Integer, ForeignKey(CHARACTERS_ID), nullable=False)
    role: Mapped[str | None] = mapped_column(
        String, nullable=True
    )  # e.g., "protagonist", "antagonist", "supporting"
    notes: Mapped[str | None] = mapped_column(Text)  # Character-specific notes for this book
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    book: Mapped["Book"] = relationship("Book", back_populates="character_links")
    character: Mapped["Character"] = relationship("Character", back_populates="book_links")


# ── ChapterCharacter (Chapter ↔ Character join) ────────────────────────────────


class ChapterCharacter(Base):
    """
    Represents the many-to-many relationship between chapters and characters.
    Allows tracking which characters appear in which chapters.
    """

    __tablename__: str = "chapter_characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    chapter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(CHAPTERS_ID, ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(CHARACTERS_ID, ondelete="CASCADE"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # Optional notes about the character's role in this chapter
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    chapter: Mapped["Chapter"] = relationship("Chapter", back_populates="chapter_character_links")
    character: Mapped["Character"] = relationship(
        "Character", back_populates="chapter_character_links"
    )

    __table_args__: dict[str, bool] = {"sqlite_autoincrement": True}


# ── Tag ────────────────────────────────────────────────────────────────────────


class Tag(Base):
    """
    Represents a tag/label that can be applied to various entities
    (books, chapters, characters, series) within a project.
    """

    __tablename__: str = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    color: Mapped[str | None] = mapped_column(
        String, nullable=True
    )  # Hex color code for UI display
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="tags")
    # Many-to-many relationships
    book_links: Mapped[list["TagBook"]] = relationship(
        "TagBook", back_populates="tag", cascade=ALL_DELETE_ORPHAN
    )
    chapter_links: Mapped[list["TagChapter"]] = relationship(
        "TagChapter", back_populates="tag", cascade=ALL_DELETE_ORPHAN
    )
    character_links: Mapped[list["TagCharacter"]] = relationship(
        "TagCharacter", back_populates="tag", cascade=ALL_DELETE_ORPHAN
    )
    series_links: Mapped[list["TagSeries"]] = relationship(
        "TagSeries", back_populates="tag", cascade=ALL_DELETE_ORPHAN
    )


# ── Tag junctions ──────────────────────────────────────────────────────────────


class TagBook(Base):
    """Links tags to books."""

    __tablename__: str = "tag_books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(TAGS_ID, ondelete="CASCADE"), nullable=False
    )
    book_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(BOOKS_ID, ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    tag: Mapped["Tag"] = relationship("Tag", back_populates="book_links")
    book: Mapped["Book"] = relationship("Book", back_populates="tag_links")


class TagChapter(Base):
    """Links tags to chapters."""

    __tablename__: str = "tag_chapters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(TAGS_ID, ondelete="CASCADE"), nullable=False
    )
    chapter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(CHAPTERS_ID, ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    tag: Mapped["Tag"] = relationship("Tag", back_populates="chapter_links")
    chapter: Mapped["Chapter"] = relationship("Chapter", back_populates="tag_links")


class TagCharacter(Base):
    """Links tags to characters."""

    __tablename__: str = "tag_characters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(TAGS_ID, ondelete="CASCADE"), nullable=False
    )
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(CHARACTERS_ID, ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    tag: Mapped["Tag"] = relationship("Tag", back_populates="character_links")
    character: Mapped["Character"] = relationship("Character", back_populates="tag_links")


class TagSeries(Base):
    """Links tags to series."""

    __tablename__: str = "tag_series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(TAGS_ID, ondelete="CASCADE"), nullable=False
    )
    series_id: Mapped[int] = mapped_column(
        Integer, ForeignKey(SERIES_ID, ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    tag: Mapped["Tag"] = relationship("Tag", back_populates="series_links")
    series: Mapped["Series"] = relationship("Series", back_populates="tag_links")


# ── History ────────────────────────────────────────────────────────────────────


class ChapterHistory(Base):
    __tablename__: str = "chapter_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chapter_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    book_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Server-side default is required: history rows are inserted by the SQLite
    # triggers (store_chapter_history), which never pass this column
    history_created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CharacterHistory(Base):
    __tablename__: str = "character_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    character_id: Mapped[int] = mapped_column(Integer, nullable=False)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    aliases: Mapped[str | None] = mapped_column(String, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Server-side default is required: history rows are inserted by the SQLite
    # triggers (store_character_history), which never pass this column
    history_created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CharacterNameCandidate(Base):
    """A name mentioned in prose (from `scripts/scan_character_names.py`'s
    spaCy scan) or checked ad hoc via the name registry, cross-referenced
    against `Character`. Persists across rescans so `ignored` (place names,
    honorifics, org names) stays curated rather than re-triaged every run,
    and so `check_name_availability`/`search_name_registry` have something
    to consult even for names that were never promoted to a full Character.
    """

    __tablename__: str = "character_name_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID))
    name: Mapped[str] = mapped_column(String, nullable=False)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String, nullable=False)  # known/same-forename/new
    matched_character_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(CHARACTERS_ID), nullable=True
    )
    first_seen: Mapped[str | None] = mapped_column(String, nullable=True)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (Index("ix_character_name_candidates_project_id", "project_id"),)


class LoreHistory(Base):
    __tablename__: str = "lore_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(Integer, nullable=False)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    folder_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Server-side default is required: history rows are inserted by the SQLite
    # trigger (store_lore_history), which never passes this column
    history_created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# ── Editions (published edition/version control) ───────────────────────────────


class Edition(Base):
    """A published, immutable snapshot of a book at a point in time.

    Chapter/act content is never copied here -- `edition_chapters`/
    `edition_acts` are a frozen manifest (which chapters existed, in what
    order, under what title) and chapter body text is resolved on demand
    from `chapter_history` (see api/utils/edition_resolver.py). This keeps
    the whole feature append-only: `createEdition` is the only mutation that
    ever writes to these three tables, and there is deliberately no
    update/delete -- once created, an edition never changes.

    Front matter (title/synopsis/dedication) is deliberately NOT frozen
    here -- an edition is a snapshot of the manuscript (chapters/acts),
    not of marketing copy. Fixing a typo in the synopsis shouldn't force a
    new edition, and shouldn't leave a past edition's export stuck showing
    the old, wrong text either. Every export (live or a specific past
    edition) always reads Book.title/synopsis/dedication live. (An earlier
    version of this model had synopsis_snapshot/dedication_snapshot/
    title_snapshot columns; removed once it became clear title_snapshot
    was already dead by the same reasoning -- see the migration that
    dropped them for the incident that prompted this.)
    """

    __tablename__: str = "editions"
    __table_args__ = (
        UniqueConstraint("book_id", "edition_number", name="uq_editions_book_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey(BOOKS_ID), nullable=False)
    edition_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Server-side default, matching ChapterHistory.history_created_at, not a
    # Python-side default -- the content-resolution rule (edition_resolver.py)
    # compares this against chapter_history.history_created_at, and both need
    # the same (whole-second) truncation for that comparison to be correct
    # for edits landing in the same second an edition was created.
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    book: Mapped["Book"] = relationship("Book", back_populates="editions")
    chapters: Mapped[list["EditionChapter"]] = relationship(
        "EditionChapter", back_populates="edition", cascade=ALL_DELETE_ORPHAN
    )
    acts: Mapped[list["EditionAct"]] = relationship(
        "EditionAct", back_populates="edition", cascade=ALL_DELETE_ORPHAN
    )


class EditionChapter(Base):
    """Frozen manifest row: one chapter as it existed when its edition was
    created. Deliberately has no `content` column -- body text is resolved
    on demand rather than duplicated here. `chapter_id` has no FK constraint
    (matching ChapterHistory's convention) since the live chapter may later
    be deleted or re-sequenced without invalidating this record of "it
    existed, in this position, under this title, at this time."
    """

    __tablename__: str = "edition_chapters"
    __table_args__ = (
        Index("idx_edition_chapters_edition", "edition_id"),
        Index("idx_edition_chapters_chapter", "chapter_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(Integer, ForeignKey(EDITIONS_ID), nullable=False)
    chapter_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    edition: Mapped["Edition"] = relationship("Edition", back_populates="chapters")


class EditionAct(Base):
    """Frozen act-structure row for an edition. Acts have no history
    mechanism of their own, so the structure is captured in full at edition
    creation time rather than resolved dynamically.
    """

    __tablename__: str = "edition_acts"
    __table_args__ = (Index("idx_edition_acts_edition", "edition_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    edition_id: Mapped[int] = mapped_column(Integer, ForeignKey(EDITIONS_ID), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at_chapter: Mapped[int] = mapped_column(Integer, nullable=False)

    edition: Mapped["Edition"] = relationship("Edition", back_populates="acts")


# ── Lore ───────────────────────────────────────────────────────────────────────


class LoreFolder(Base):
    """
    Represents a folder in the lore organizational structure.
    Folders can be nested to create a hierarchical tree structure.
    """

    __tablename__: str = "lore_folders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID), nullable=False)
    parent_folder_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(LORE_FOLDERS_ID), nullable=True
    )  # NULL = root folder
    name: Mapped[str] = mapped_column(String, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0)  # For manual ordering within parent
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="lore_folders")
    parent: Mapped["LoreFolder | None"] = relationship(
        "LoreFolder", remote_side=[id], back_populates="subfolders"
    )
    subfolders: Mapped[list["LoreFolder"]] = relationship(
        "LoreFolder",
        back_populates="parent",
        cascade=ALL_DELETE_ORPHAN,
    )
    documents: Mapped[list["LoreDocument"]] = relationship(
        "LoreDocument", back_populates="folder", cascade=ALL_DELETE_ORPHAN
    )


class LoreDocument(Base):
    """
    Represents a markdown document containing worldbuilding notes,
    histories, or other lore related to the project.
    """

    __tablename__: str = "lore_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID), nullable=False)
    folder_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(LORE_FOLDERS_ID), nullable=True
    )  # NULL = root level
    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)  # Markdown content
    position: Mapped[int] = mapped_column(Integer, default=0)  # For manual ordering within folder
    # Archived docs are hidden from default listings/browsing/search but stay
    # fetchable by ID.
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="lore_documents")
    folder: Mapped["LoreFolder | None"] = relationship("LoreFolder", back_populates="documents")


# ── Temporal timeline system ──────────────────────────────────

TIMELINE_EVENTS_ID = "timeline_events.id"


class RelationType(enum.Enum):
    """How a chapter's start relates to its target chapter/event."""

    AFTER_PREVIOUS = "AFTER_PREVIOUS"
    AFTER_CHAPTER = "AFTER_CHAPTER"
    AFTER_EVENT = "AFTER_EVENT"
    CONCURRENT = "CONCURRENT"
    FLASHBACK = "FLASHBACK"
    ABSOLUTE = "ABSOLUTE"


class DurationUnit(enum.Enum):
    MINUTES = "MINUTES"
    HOURS = "HOURS"
    DAYS = "DAYS"
    WEEKS = "WEEKS"
    MONTHS = "MONTHS"
    YEARS = "YEARS"


class PrecisionType(enum.Enum):
    """How firmly the relation itself is stated in the text."""

    EXACT = "EXACT"
    APPROXIMATE = "APPROXIMATE"
    VAGUE = "VAGUE"


class ConfidenceLevel(enum.Enum):
    """How sure the extraction is that the relation is correct at all.

    Independent of PrecisionType: a chapter can state an exact relation
    with low confidence it's the right reading, or a vague one that is
    nonetheless uncontradicted.
    """

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class TimelineEvent(Base):
    """A named anchor point on the story timeline ("The Battle", "The Treaty").

    Events act as stable cross-book reference points: chapters relate to them
    via ChapterTemporalMarker.relation_target_event_id.
    """

    __tablename__: str = "timeline_events"
    __table_args__ = (
        Index("idx_timeline_event_project", "project_id", "calculated_day"),
        Index("idx_timeline_event_series", "series_id", "calculated_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID), nullable=False)
    series_id: Mapped[int | None] = mapped_column(Integer, ForeignKey(SERIES_ID), nullable=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    calculated_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_anchor: Mapped[bool] = mapped_column(Boolean, default=False)
    source_chapter_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(CHAPTERS_ID), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ChapterTemporalMarker(Base):
    """Temporal metadata for a chapter — one row per chapter, one relation.

    The relation (relation_type + target + duration offset) anchors the
    chapter's start; chapter_duration_* alone derives its end. Calculated
    positions are solver output, never author input.
    """

    __tablename__: str = "chapter_temporal_markers"
    __table_args__ = (
        UniqueConstraint("chapter_id"),
        CheckConstraint(
            "(relation_target_chapter_id IS NULL OR relation_target_event_id IS NULL)",
            name="only_one_relation_target",
        ),
        CheckConstraint(
            "(duration_value IS NULL AND duration_unit IS NULL)"
            " OR (duration_value IS NOT NULL AND duration_unit IS NOT NULL)",
            name="duration_consistency",
        ),
        Index("idx_temporal_chapter", "chapter_id"),
        Index("idx_temporal_project_day", "project_id", "calculated_start_day"),
        Index("idx_temporal_series_day", "series_id", "calculated_start_day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chapter_id: Mapped[int] = mapped_column(Integer, ForeignKey(CHAPTERS_ID), nullable=False)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey(BOOKS_ID), nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey(PROJECTS_ID), nullable=False)
    series_id: Mapped[int | None] = mapped_column(Integer, ForeignKey(SERIES_ID), nullable=True)

    # The relation as originally written, kept for provenance/display
    temporal_relation: Mapped[str | None] = mapped_column(String, nullable=True)
    relation_type: Mapped[RelationType] = mapped_column(Enum(RelationType), nullable=False)
    relation_target_chapter_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(CHAPTERS_ID), nullable=True
    )
    relation_target_event_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey(TIMELINE_EVENTS_ID), nullable=True
    )

    # Offset from the target to this chapter's start
    duration: Mapped[str | None] = mapped_column(String, nullable=True)
    duration_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_unit: Mapped[DurationUnit | None] = mapped_column(Enum(DurationUnit), nullable=True)

    # How much story-time this chapter's own action covers (derives the end)
    chapter_duration_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chapter_duration_unit: Mapped[DurationUnit | None] = mapped_column(
        Enum(DurationUnit), nullable=True
    )

    precision: Mapped[PrecisionType | None] = mapped_column(Enum(PrecisionType), nullable=True)
    confidence: Mapped[ConfidenceLevel | None] = mapped_column(Enum(ConfidenceLevel), nullable=True)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String, default="user")  # "user" | "ai"

    # Solver output
    calculated_start_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calculated_end_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calculation_error: Mapped[str | None] = mapped_column(String, nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    chapter: Mapped["Chapter"] = relationship("Chapter", foreign_keys=[chapter_id])
    relation_target_chapter: Mapped["Chapter | None"] = relationship(
        "Chapter", foreign_keys=[relation_target_chapter_id]
    )
    relation_target_event: Mapped["TimelineEvent | None"] = relationship(
        "TimelineEvent", foreign_keys=[relation_target_event_id]
    )


# ── Owner authentication ───────────────────────────────────────────────────────


class OwnerAuth(Base):
    """The single owner's login state. Always one row, with id 1.

    Holds only hashes and the cookie-signing secret, never a plain password or
    token. See services/auth.py.
    """

    __tablename__: str = "owner_auth"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    password_hash: Mapped[str] = mapped_column(String)
    # Signs session cookies; replaced on every password change, which ends all sessions
    session_secret: Mapped[str] = mapped_column(String)
    # SHA-256 of the API token used by the MCP server and scripts, if one exists
    api_token_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
