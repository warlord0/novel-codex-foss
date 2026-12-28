"""Tests for Pydantic schemas (api/schemas.py).

Covers:
- ORMBase ORM-mode inheritance
- Field defaults and optional fields
- Field length constraints
- Forward-reference resolution (LoreFolderResponse)
- Composite response schemas
- Round-trip: ORM object → response schema via model_validate
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import datetime

import pytest
import schemas
from pydantic import ValidationError

# ── ORMBase ────────────────────────────────────────────────────────────────────


def test_orm_base_from_attributes_enabled():
    """ORMBase has from_attributes=True so model_validate works on ORM-like objects."""

    class FakeORM:
        id = 1
        title = "Test Series"
        description = "desc"
        project_id = 1
        cover_image = None
        genres = None
        rating = None
        created_at = datetime(2024, 1, 1)

    result = schemas.SeriesResponse.model_validate(FakeORM())
    assert result.id == 1
    assert result.title == "Test Series"


def test_orm_base_inherited_by_all_response_schemas():
    """Every Response schema must have from_attributes enabled via ORMBase."""
    response_classes = [
        schemas.SeriesResponse,
        schemas.BookResponse,
        schemas.ActResponse,
        schemas.ChapterResponse,
        schemas.CharacterResponse,
        schemas.ChapterCharacterResponse,
        schemas.LoreFolderResponse,
        schemas.LoreDocumentResponse,
        schemas.LoreDocumentListResponse,
    ]
    for cls in response_classes:
        assert cls.model_config.get("from_attributes") is True, (
            f"{cls.__name__} is missing from_attributes=True"
        )


# ── Series schemas ─────────────────────────────────────────────────────────────


def test_series_optional_metadata_fields():
    schema = schemas.SeriesCreate(title="The Saga", project_id=1)
    assert schema.cover_image is None
    assert schema.genres is None
    assert schema.rating is None


def test_series_update_all_optional():
    schema = schemas.SeriesUpdate()
    assert schema.title is None
    assert schema.description is None


# ── Book schemas ───────────────────────────────────────────────────────────────


def test_book_cover_position_defaults():
    schema = schemas.BookCreate(title="First Book", project_id=1)
    assert schema.cover_x == 50.0
    assert schema.cover_y == 50.0
    assert schema.cover_zoom == 1.0


def test_book_publish_to_web_defaults_false():
    schema = schemas.BookCreate(title="Draft", project_id=1)
    assert schema.publish_to_web is False


def test_book_response_additive_only_fields():
    """BookResponse should only add id, project_id, series_title on top of BookBase."""
    data = {
        "id": 10,
        "project_id": 1,
        "title": "Novel",
        "series_title": "Great Series",
        "word_count": 80000,
        "cover_x": 50.0,
        "cover_y": 50.0,
        "cover_zoom": 1.0,
    }
    result = schemas.BookResponse.model_validate(data)
    assert result.id == 10
    assert result.series_title == "Great Series"
    assert result.word_count == 80000


# ── Chapter schemas ────────────────────────────────────────────────────────────


def test_chapter_content_max_length_accepted():
    """Content up to the limit should pass validation."""
    long_content = "a" * 100
    schema = schemas.ChapterCreate(sequence=1, title="Ch1", book_id=1, content=long_content)
    assert len(schema.content) == 100


def test_chapter_content_exceeds_max_length_rejected():
    """Content beyond MAX_CHAPTER_CONTENT_LENGTH should fail."""
    too_long = "x" * (schemas.MAX_CHAPTER_CONTENT_LENGTH + 1)
    with pytest.raises(ValidationError):
        schemas.ChapterCreate(sequence=1, title="Ch1", book_id=1, content=too_long)


def test_chapter_word_count_defaults_zero():
    schema = schemas.ChapterCreate(sequence=1, title="Prologue", book_id=2)
    assert schema.word_count == 0


def test_chapter_list_response_has_no_full_content():
    """ChapterListResponse exposes content_preview, not content."""
    fields = schemas.ChapterListResponse.model_fields
    assert "content_preview" in fields
    assert "content" not in fields


# ── Character schemas ──────────────────────────────────────────────────────────


def test_character_description_max_length_accepted():
    desc = "d" * 1000
    schema = schemas.CharacterCreate(name="Alice", project_id=1, description=desc)
    assert len(schema.description) == 1000


def test_character_description_exceeds_max_length_rejected():
    too_long = "d" * (schemas.MAX_CHARACTER_DESCRIPTION_LENGTH + 1)
    with pytest.raises(ValidationError):
        schemas.CharacterCreate(name="Alice", project_id=1, description=too_long)


def test_character_portrait_position_defaults():
    schema = schemas.CharacterCreate(name="Bob", project_id=1)
    assert schema.portrait_x == 50.0
    assert schema.portrait_y == 20.0
    assert schema.portrait_zoom == 1.0


def test_character_boolean_defaults_false():
    schema = schemas.CharacterCreate(name="Carol", project_id=1)
    assert schema.skip_in_character_finder is False
    assert schema.is_favourite is False


# ── Lore schemas ───────────────────────────────────────────────────────────────


def test_lore_document_content_max_length_rejected():
    too_long = "x" * (schemas.MAX_LORE_CONTENT_LENGTH + 1)
    with pytest.raises(ValidationError):
        schemas.LoreDocumentCreate(title="World History", project_id=1, content=too_long)


def test_lore_document_list_response_has_no_full_content():
    """LoreDocumentListResponse exposes content_preview, not content."""
    fields = schemas.LoreDocumentListResponse.model_fields
    assert "content_preview" in fields
    assert "content" not in fields


def test_lore_folder_response_forward_ref_resolved():
    """LoreFolderResponse.subfolders is a valid typed list after model_rebuild()."""
    now = datetime(2024, 1, 1)
    data = {
        "id": 1,
        "project_id": 1,
        "name": "Root",
        "parent_folder_id": None,
        "position": 0,
        "created_at": now,
        "updated_at": now,
        "subfolders": [
            {
                "id": 2,
                "project_id": 1,
                "name": "Sub",
                "parent_folder_id": 1,
                "position": 0,
                "created_at": now,
                "updated_at": now,
                "subfolders": [],
                "documents": [],
            }
        ],
        "documents": [],
    }
    result = schemas.LoreFolderResponse.model_validate(data)
    assert len(result.subfolders) == 1
    assert result.subfolders[0].name == "Sub"
