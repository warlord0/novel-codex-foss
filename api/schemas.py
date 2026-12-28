from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# Content length limits (reasonable for local use)
MAX_CHAPTER_CONTENT_LENGTH = 9_999_999  # ~10MB of text (about 1.5M words)
MAX_LORE_CONTENT_LENGTH = 5_000_000  # ~5MB of text
MAX_CHARACTER_DESCRIPTION_LENGTH = 100_000  # ~100KB (plenty for character notes)


class ORMBase(BaseModel):
    """Base for all response schemas that are built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


# ── Series ─────────────────────────────────────────────────────────────────────


class SeriesBase(BaseModel):
    title: str
    description: str | None = None
    cover_image: str | None = None
    genres: str | None = None  # Comma-separated list e.g., "Action, Thriller, Superhero"
    rating: str | None = None  # e.g., "12+", "18+", "General"


class SeriesCreate(SeriesBase):
    project_id: int


class SeriesUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    cover_image: str | None = None
    genres: str | None = None
    rating: str | None = None


class SeriesResponse(ORMBase, SeriesBase):
    id: int
    project_id: int
    created_at: datetime | None = None


# ── Book ───────────────────────────────────────────────────────────────────────


class BookBase(BaseModel):
    title: str
    synopsis: str | None = None
    dedication: str | None = None
    cover_image: str | None = None
    cover_x: float | None = 50.0
    cover_y: float | None = 50.0
    cover_zoom: float | None = 1.0
    word_count: int | None = None
    series_id: int | None = None
    series_number: int | None = None
    # Metadata fields
    asin: str | None = None
    isbn: str | None = None
    goodreads_id: str | None = None
    published_date: datetime | None = None
    publish_to_web: bool | None = False
    age_rating: str | None = None  # e.g., "0-2", "3-5", "6-8", "9-12", "13-17", "18+"
    genres: str | None = None  # Comma-separated, e.g., "Fantasy, Adventure"


class BookCreate(BookBase):
    project_id: int


class BookResponse(ORMBase, BookBase):
    id: int
    project_id: int
    series_title: str | None = None
    cover_image_thumbnail: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── Act ────────────────────────────────────────────────────────────────────────


class ActBase(BaseModel):
    title: str
    sequence: int
    starts_at_chapter: int
    description: str | None = None


class ActCreate(ActBase):
    book_id: int


class ActResponse(ORMBase, ActBase):
    id: int
    book_id: int
    created_at: datetime
    updated_at: datetime


# ── Chapter ────────────────────────────────────────────────────────────────────


class ChapterBase(BaseModel):
    sequence: int
    title: str
    content: str | None = Field(None, max_length=MAX_CHAPTER_CONTENT_LENGTH)
    word_count: int | None = 0


class ChapterCreate(ChapterBase):
    book_id: int


class ChapterResponse(ORMBase, ChapterBase):
    id: int
    book_id: int
    created_at: datetime
    updated_at: datetime
    american_spellings_count: int | None = None


class ChapterListResponse(ORMBase):
    """Response model for chapter lists without full content."""

    id: int
    book_id: int
    sequence: int
    title: str
    content_preview: str | None = None  # First ~300 chars of content
    word_count: int | None = 0
    created_at: datetime
    updated_at: datetime


# ── Character ──────────────────────────────────────────────────────────────────


class CharacterBase(BaseModel):
    name: str
    aliases: str | None = None
    description: str | None = Field(None, max_length=MAX_CHARACTER_DESCRIPTION_LENGTH)
    skip_in_character_finder: bool | None = False
    is_favourite: bool | None = False
    portrait_x: float | None = 50.0
    portrait_y: float | None = 20.0
    portrait_zoom: float | None = 1.0


class CharacterCreate(CharacterBase):
    project_id: int


class CharacterResponse(ORMBase, CharacterBase):
    id: int
    project_id: int
    portrait_image: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    american_spellings_count: int | None = None


# ── BookCharacter ──────────────────────────────────────────────────────────────


class BookCharacterBase(BaseModel):
    role: str | None = None
    notes: str | None = None


# ── ChapterCharacter ───────────────────────────────────────────────────────────


class ChapterCharacterBase(BaseModel):
    chapter_id: int
    character_id: int
    notes: str | None = None


class ChapterCharacterResponse(ORMBase, ChapterCharacterBase):
    id: int
    created_at: datetime


# ── Lore ───────────────────────────────────────────────────────────────────────


class LoreFolderBase(BaseModel):
    name: str
    parent_folder_id: int | None = None
    position: int | None = 0


class LoreFolderResponse(ORMBase, LoreFolderBase):
    id: int
    project_id: int
    created_at: datetime
    updated_at: datetime
    subfolders: list["LoreFolderResponse"] = []
    documents: list["LoreDocumentListResponse"] = []


class LoreDocumentBase(BaseModel):
    title: str
    content: str | None = Field(None, max_length=MAX_LORE_CONTENT_LENGTH)
    folder_id: int | None = None
    position: int | None = 0


class LoreDocumentCreate(LoreDocumentBase):
    project_id: int


class LoreDocumentResponse(ORMBase, LoreDocumentBase):
    id: int
    project_id: int
    is_archived: bool = False
    created_at: datetime
    updated_at: datetime
    american_spellings_count: int | None = None


class LoreDocumentListResponse(ORMBase):
    """Response model for lore document lists without full content."""

    id: int
    project_id: int
    folder_id: int | None = None
    title: str
    content_preview: str | None = None  # First ~400 chars of content
    position: int | None = 0
    is_archived: bool = False
    created_at: datetime
    updated_at: datetime


# Temporal timeline system is GraphQL-only now -- every
# CRUD and computed-view schema retired (see
# archive/graphql-poc-proposal.md "Phase 12"/"Phase 13").

# Resolve forward references for self-referential models
LoreFolderResponse.model_rebuild()
