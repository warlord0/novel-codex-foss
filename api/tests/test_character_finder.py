"""Tests for character finder functionality."""

from models import Chapter, Character
from routes.character_finder import extract_name_parts


def _make_chapter(db_session, **fields) -> Chapter:
    chapter = Chapter(**fields)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)
    return chapter


def test_character_finder_basic_detection(client, sample_book, sample_character, db_session):
    """Test basic character detection in chapter content."""
    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Test Chapter",
        content="John Smith walked into the room. He said hello.",
        word_count=10,
    )

    # Find characters in chapter
    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    assert response.status_code == 200
    result = response.json()

    # Should find John Smith
    assert len(result["matches"]) == 1
    match = result["matches"][0]
    assert match["character_id"] == sample_character.id
    assert match["character_name"] == "John Smith"
    assert match["mention_count"] >= 1
    assert match["is_featured"] is True  # Has dialogue attribution


def test_character_finder_dialogue_detection(client, sample_book, sample_character, db_session):
    """Test character detection with dialogue attribution."""
    content = """
    "Hello there," John said with a smile.
    "How are you?" asked John Smith.
    John replied, "I'm doing well, thanks."
    """

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Dialogue Test",
        content=content,
        word_count=20,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    match = result["matches"][0]
    # Should be featured due to dialogue attribution
    assert match["is_featured"] is True
    assert match["presence_score"] > 1.0  # High presence score


def test_character_finder_alias_detection(client, sample_book, sample_character, db_session):
    """Test character detection using aliases."""
    content = "Johnny walked in. J.S. said hello. John Smith nodded."

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Alias Test",
        content=content,
        word_count=10,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    # Should detect all three mentions (Johnny, J.S., John Smith)
    assert len(result["matches"]) == 1
    match = result["matches"][0]
    assert match["mention_count"] >= 3


def test_character_finder_action_verbs(client, sample_book, sample_character, db_session):
    """Test character presence with action verbs."""
    content = "John Smith walked to the door. He opened it and stepped outside."

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Action Test",
        content=content,
        word_count=12,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    match = result["matches"][0]
    # Should have elevated presence due to action verbs
    assert match["presence_score"] > 0.5


def test_character_finder_in_dialogue_mention(client, sample_book, sample_character, db_session):
    """Test character mentioned in dialogue (not featured)."""
    jane = Character(
        project_id=sample_book.project_id,
        name="Jane Doe",
        description="Another character",
    )
    db_session.add(jane)
    db_session.commit()
    db_session.refresh(jane)

    # Jane talks about John (John is mentioned but not present)
    content = '"Have you seen John Smith today?" Jane Doe asked.'

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Mention Test",
        content=content,
        word_count=8,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    # Should find both characters
    assert len(result["matches"]) == 2

    john_match = next(m for m in result["matches"] if m["character_id"] == sample_character.id)
    jane_match = next(m for m in result["matches"] if m["character_id"] == jane.id)

    # John mentioned in dialogue (lower presence)
    assert john_match["is_featured"] is False
    assert john_match["presence_score"] < jane_match["presence_score"]

    # Jane has dialogue attribution (featured)
    assert jane_match["is_featured"] is True


def test_character_finder_skip_character(client, sample_book, db_session):
    """Test that characters marked to skip are not found."""
    skipped_char = Character(
        project_id=sample_book.project_id,
        name="Skip Me",
        skip_in_character_finder=True,
    )
    db_session.add(skipped_char)
    db_session.commit()

    content = "Skip Me walked into the room."

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Skip Test",
        content=content,
        word_count=6,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    # Should not find the skipped character
    assert len(result["matches"]) == 0


def test_character_finder_context_extraction(client, sample_book, sample_character, db_session):
    """Test that context snippets are extracted correctly."""
    content = "The sun was shining brightly. John Smith walked down the street with a smile."

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Context Test",
        content=content,
        word_count=14,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    result = response.json()

    match = result["matches"][0]
    assert len(match["contexts"]) > 0
    # Context should include the character name
    assert "John Smith" in match["contexts"][0]


def test_character_finder_empty_chapter(client, sample_book, sample_character, db_session):
    """Test character finder with empty chapter."""
    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Empty Chapter",
        content="",
        word_count=0,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    assert response.status_code == 200
    result = response.json()

    # Should return empty matches
    assert len(result["matches"]) == 0


def test_character_finder_nonexistent_chapter(client):
    """Test character finder with non-existent chapter."""
    response = client.get("/api/v1/character-finder/chapters/99999")
    assert response.status_code == 404


def test_extract_name_parts_handles_accented_letters():
    """Regression test: [a-zA-Z0-9.]+ used to treat any accented letter as
    a separator (like a space or hyphen), silently fragmenting names --
    "Ibarra, Lucía" became parts ["luc", "a", "ibarra"] instead of
    ["lucía", "ibarra"], so neither the mangled first name nor (in
    first-name-only mentions) anything else matched real chapter text."""
    parts = extract_name_parts("Ibarra, Lucía")
    assert parts["all_parts"] == ["lucía", "ibarra"]
    assert parts["first_names"] == ["lucía"]
    assert parts["last_names"] == ["ibarra"]


def test_character_finder_detects_accented_first_name_only_mention(
    client, sample_book, db_session, sample_project
):
    """A character named "Ibarra, Lucía" mentioned only by her accented
    first name (no surname anywhere in the chapter) must still be found."""
    character = Character(project_id=sample_project.id, name="Ibarra, Lucía")
    db_session.add(character)
    db_session.commit()

    chapter = _make_chapter(
        db_session,
        book_id=sample_book.id,
        sequence=1,
        title="Accented Name Test",
        content="Lucía kept the monitor open for grid data. She read it twice.",
        word_count=12,
    )

    response = client.get(f"/api/v1/character-finder/chapters/{chapter.id}")
    assert response.status_code == 200
    result = response.json()

    assert len(result["matches"]) == 1
    assert result["matches"][0]["character_id"] == character.id
    assert result["matches"][0]["mention_count"] >= 1
