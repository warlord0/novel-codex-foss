"""Tests for the REST character endpoints that stay REST after the GraphQL
migration: batch-create, single-get, spelling-check, and convert-spelling
(see routes/characters.py's header comment for why each is kept).
Create/read-all/update/delete moved to GraphQL -- see
test_graphql_characters.py. with-books retired in the tool-surface audit --
Character.bookIds now covers it, see test_graphql_characters.py.
"""

from models import Character


def _make_character(db_session, sample_project, **overrides):
    character = Character(
        project_id=sample_project.id,
        name=overrides.pop("name", "Alice Wonder"),
        aliases=overrides.pop("aliases", ""),
        description=overrides.pop("description", ""),
        **overrides,
    )
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)
    return character


def test_check_character_spelling_retrospective(client, sample_project, db_session):
    """spelling-check counts American spellings on an existing character without the description."""
    character = _make_character(
        db_session, sample_project, description="The color and armor were analyzed."
    )

    response = client.get(f"/api/v1/characters/{character.id}/spelling-check")

    assert response.status_code == 200
    data = response.json()
    assert data == {"character_id": character.id, "american_spellings_count": 3}


def test_check_character_spelling_not_found(client):
    response = client.get("/api/v1/characters/999999/spelling-check")
    assert response.status_code == 404


def test_convert_character_spelling(client, sample_project, db_session):
    """convert-spelling replaces American spellings and the count drops to zero."""
    character = _make_character(
        db_session, sample_project, description="The color and armor were analyzed."
    )

    response = client.post(f"/api/v1/characters/{character.id}/convert-spelling")

    assert response.status_code == 200
    data = response.json()
    assert data["description"] == "The colour and armour were analysed."
    assert data["american_spellings_count"] == 0

    # The store_character_history trigger (raw SQL via Alembic) snapshots the
    # pre-conversion description, but the test DB is built from Base.metadata
    # rather than the migrations, so it isn't present here — see test_history.py.


def test_create_characters_batch(client, sample_project, db_session):
    """Test creating multiple characters in one call."""
    payload = [
        {"project_id": sample_project.id, "name": "Bob", "description": "First"},
        {"project_id": sample_project.id, "name": "Carol", "description": "Second"},
    ]
    response = client.post("/api/v1/characters/batch", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert {c["name"] for c in data} == {"Bob", "Carol"}
    assert all(c["project_id"] == sample_project.id for c in data)
    assert all("id" in c for c in data)

    # Both are actually persisted, not just echoed back
    names = {
        c.name
        for c in db_session.query(Character).filter(Character.project_id == sample_project.id)
    }
    assert {"Bob", "Carol"}.issubset(names)


def test_create_characters_batch_empty_list(client):
    """An empty batch is a no-op, not an error."""
    response = client.post("/api/v1/characters/batch", json=[])

    assert response.status_code == 200
    assert response.json() == []


def test_get_character_by_id(client, sample_character):
    """Test retrieving a specific character."""
    response = client.get(f"/api/v1/characters/{sample_character.id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == sample_character.id
    assert data["name"] == sample_character.name


def test_get_nonexistent_character(client):
    """Test retrieving a character that doesn't exist."""
    response = client.get("/api/v1/characters/99999")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()
