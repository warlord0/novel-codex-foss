"""Tests for the Character GraphQL queries and mutations (Phase 7 --
see archive/graphql-poc-proposal.md "Phase 7: Character").

Reuses the same local `_graphql` helper pattern as test_graphql_books.py/
test_graphql_series.py. Mutation tests rely on conftest.py's
disable_embeddings fixture (autouse) to no-op embed_character/
delete_character_embedding -- otherwise these would fire real Ollama
calls and contaminate the dev database, per that fixture's own docstring.
"""

from models import Book, BookCharacter, Chapter, ChapterCharacter, Character


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def test_characters_list_favourites_first(client, db_session, sample_project):
    regular = Character(project_id=sample_project.id, name="Zed", is_favourite=False)
    favourite = Character(project_id=sample_project.id, name="Amy", is_favourite=True)
    db_session.add_all([regular, favourite])
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { characters(projectId: $projectId) { id name isFavourite } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    items = result["data"]["characters"]
    names = [c["name"] for c in items]
    assert names.index("Amy") < names.index("Zed")
    assert next(c for c in items if c["name"] == "Amy")["isFavourite"] is True


def test_characters_list_without_project_filter(client, sample_character):
    result = _graphql(client, "{ characters { id name } }")
    assert "errors" not in result
    ids = [c["id"] for c in result["data"]["characters"]]
    assert str(sample_character.id) in ids


def test_character_single(client, sample_character):
    result = _graphql(
        client,
        """
        query($id: ID!) {
          character(id: $id) {
            id name aliases description projectId
            skipInCharacterFinder isFavourite
            portraitX portraitY portraitZoom
            createdAt updatedAt
          }
        }
        """,
        {"id": sample_character.id},
    )
    assert "errors" not in result
    data = result["data"]["character"]
    assert data["id"] == str(sample_character.id)
    assert data["name"] == "John Smith"
    assert data["aliases"] == "Johnny, J.S."
    assert data["description"] == "A test character"
    assert data["skipInCharacterFinder"] is False
    assert data["isFavourite"] is False
    assert data["portraitX"] == 50.0
    assert data["portraitY"] == 20.0
    assert data["portraitZoom"] == 1.0


def test_character_not_found(client):
    result = _graphql(client, "{ character(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["character"] is None


def test_character_book_ids(client, db_session, sample_character, sample_book):
    """bookIds -- retired the separate get_character_with_books REST tool
    (tool-surface audit, see archive/graphql-poc-proposal.md);
    get_character_details now selects this field directly."""
    db_session.add(BookCharacter(book_id=sample_book.id, character_id=sample_character.id))
    db_session.commit()

    result = _graphql(
        client,
        "query($id: ID!) { character(id: $id) { bookIds } }",
        {"id": sample_character.id},
    )
    assert "errors" not in result
    assert result["data"]["character"]["bookIds"] == [str(sample_book.id)]


def test_character_book_ids_empty_when_unlinked(client, sample_character):
    result = _graphql(
        client,
        "query($id: ID!) { character(id: $id) { bookIds } }",
        {"id": sample_character.id},
    )
    assert "errors" not in result
    assert result["data"]["character"]["bookIds"] == []


BOOK_APPEARANCES_QUERY = """
query($id: ID!) {
  character(id: $id) {
    bookAppearances { bookId bookTitle }
  }
}
"""

FIRST_APPEARANCE_QUERY = """
query($id: ID!) {
  character(id: $id) {
    firstAppearance { bookId bookTitle chapterId chapterTitle chapterSequence }
  }
}
"""


def test_character_book_appearances_empty_when_unlinked(client, sample_character):
    result = _graphql(client, BOOK_APPEARANCES_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    assert result["data"]["character"]["bookAppearances"] == []


def test_character_book_appearances_lists_titles_no_chapter_data(
    client, db_session, sample_character, sample_book
):
    """bookAppearances is a flat title list -- no per-book chapter
    breakdown (that's firstAppearance's job, and only for the single
    earliest one overall)."""
    db_session.add(BookCharacter(book_id=sample_book.id, character_id=sample_character.id))
    db_session.commit()

    result = _graphql(client, BOOK_APPEARANCES_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    appearances = result["data"]["character"]["bookAppearances"]
    assert appearances == [{"bookId": str(sample_book.id), "bookTitle": sample_book.title}]


def test_character_book_appearances_multiple_books(
    client, db_session, sample_character, sample_book
):
    other_book = Book(title="Other Book", project_id=sample_book.project_id, word_count=0)
    db_session.add(other_book)
    db_session.commit()
    db_session.add_all(
        [
            BookCharacter(book_id=sample_book.id, character_id=sample_character.id),
            BookCharacter(book_id=other_book.id, character_id=sample_character.id),
        ]
    )
    db_session.commit()

    result = _graphql(client, BOOK_APPEARANCES_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    book_ids = {a["bookId"] for a in result["data"]["character"]["bookAppearances"]}
    assert book_ids == {str(sample_book.id), str(other_book.id)}


def test_character_first_appearance_null_when_never_tagged_in_a_chapter(
    client, db_session, sample_character, sample_book
):
    """Linked to a book (BookCharacter) but not yet tagged in any of its
    chapters (ChapterCharacter) -- null, not an error."""
    db_session.add(BookCharacter(book_id=sample_book.id, character_id=sample_character.id))
    db_session.commit()

    result = _graphql(client, FIRST_APPEARANCE_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    assert result["data"]["character"]["firstAppearance"] is None


def test_character_first_appearance_picks_earliest_chapter_in_one_book(
    client, db_session, sample_character, sample_book
):
    """Should be the lowest-sequence chapter the character is tagged in,
    not the first ChapterCharacter row created."""
    chapter_3 = Chapter(book_id=sample_book.id, sequence=3, title="Chapter Three")
    chapter_1 = Chapter(book_id=sample_book.id, sequence=1, title="Chapter One")
    db_session.add_all([chapter_3, chapter_1])
    db_session.commit()
    # Link the later chapter first, to prove ordering isn't by insertion/id.
    db_session.add(ChapterCharacter(chapter_id=chapter_3.id, character_id=sample_character.id))
    db_session.add(ChapterCharacter(chapter_id=chapter_1.id, character_id=sample_character.id))
    db_session.commit()

    result = _graphql(client, FIRST_APPEARANCE_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    first = result["data"]["character"]["firstAppearance"]
    assert first["bookId"] == str(sample_book.id)
    assert first["chapterId"] == str(chapter_1.id)
    assert first["chapterTitle"] == "Chapter One"
    assert first["chapterSequence"] == 1


def test_character_first_appearance_picks_earliest_book_by_series_number(
    client, db_session, sample_character, sample_book, sample_project
):
    """Across two books in the same series, the character's overall first
    appearance is the earliest chapter in the lower series_number book,
    even if that book's chapter has a higher id than the later book's."""
    from models import Series

    series = Series(title="Test Series", project_id=sample_project.id)
    db_session.add(series)
    db_session.commit()
    sample_book.series_id = series.id
    sample_book.series_number = 2
    book_one = Book(
        title="Book One",
        project_id=sample_project.id,
        series_id=series.id,
        series_number=1,
        word_count=0,
    )
    db_session.add(book_one)
    db_session.commit()

    # sample_book (series #2) gets the lower-id chapter; book_one (series
    # #1) gets a higher-id chapter created afterwards -- proves ordering
    # follows series_number, not chapter/book id.
    later_series_chapter = Chapter(book_id=sample_book.id, sequence=1, title="Later Series Ch.")
    db_session.add(later_series_chapter)
    db_session.commit()
    earlier_series_chapter = Chapter(book_id=book_one.id, sequence=1, title="Earlier Series Ch.")
    db_session.add(earlier_series_chapter)
    db_session.commit()

    db_session.add_all(
        [
            ChapterCharacter(chapter_id=later_series_chapter.id, character_id=sample_character.id),
            ChapterCharacter(
                chapter_id=earlier_series_chapter.id, character_id=sample_character.id
            ),
        ]
    )
    db_session.commit()

    result = _graphql(client, FIRST_APPEARANCE_QUERY, {"id": sample_character.id})
    assert "errors" not in result
    first = result["data"]["character"]["firstAppearance"]
    assert first["bookId"] == str(book_one.id)
    assert first["chapterId"] == str(earlier_series_chapter.id)


def test_character_american_spellings_count(client, db_session, sample_project):
    character_obj = Character(
        project_id=sample_project.id,
        name="Color Fan",
        description="My favorite color is gray, and I love the theater.",
    )
    db_session.add(character_obj)
    db_session.commit()
    db_session.refresh(character_obj)

    result = _graphql(
        client,
        "query($id: ID!) { character(id: $id) { americanSpellingsCount } }",
        {"id": character_obj.id},
    )
    assert "errors" not in result
    # count_american_spellings() calls out to a real LanguageTool service
    # (confirmed live -- not a pure offline dictionary lookup), so assert
    # "found something real" rather than a guessed exact count.
    assert result["data"]["character"]["americanSpellingsCount"] > 0


def test_character_american_spellings_count_none_description(client, db_session, sample_project):
    character_obj = Character(project_id=sample_project.id, name="No Description")
    db_session.add(character_obj)
    db_session.commit()
    db_session.refresh(character_obj)

    result = _graphql(
        client,
        "query($id: ID!) { character(id: $id) { americanSpellingsCount } }",
        {"id": character_obj.id},
    )
    assert "errors" not in result
    assert result["data"]["character"]["americanSpellingsCount"] == 0


# ── Mutations ─────────────────────────────────────────────────────────────


def test_create_character(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: CharacterCreateInput!) {
          createCharacter(input: $input) {
            id name aliases description skipInCharacterFinder
            isFavourite portraitX portraitY portraitZoom
          }
        }
        """,
        {
            "input": {
                "projectId": sample_project.id,
                "name": "New Character",
                "aliases": "NC",
                "description": "A brand new character",
            }
        },
    )
    assert "errors" not in result
    data = result["data"]["createCharacter"]
    assert data["name"] == "New Character"
    assert data["aliases"] == "NC"
    assert data["description"] == "A brand new character"
    assert data["skipInCharacterFinder"] is False
    # isFavourite/portraitX/Y/Zoom aren't exposed on CharacterCreateInput
    # at all -- REST's create_character silently ignores them even though
    # its request schema allows them, matched here by omission rather than
    # accept-and-discard. Model defaults apply.
    assert data["isFavourite"] is False
    assert data["portraitX"] == 50.0
    assert data["portraitY"] == 20.0
    assert data["portraitZoom"] == 1.0


def test_update_character_always_overwrites_core_fields(client, db_session, sample_project):
    existing = Character(
        project_id=sample_project.id,
        name="Old Name",
        aliases="Old Alias",
        description="Old description",
        is_favourite=True,
    )
    db_session.add(existing)
    db_session.commit()
    db_session.refresh(existing)

    # aliases/description/isFavourite omitted -> always-overwrite fields
    # clear to null/false, matching REST's update_character exactly.
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: CharacterUpdateInput!) {
          updateCharacter(id: $id, input: $input) {
            name aliases description isFavourite
          }
        }
        """,
        {"id": existing.id, "input": {"name": "New Name"}},
    )
    assert "errors" not in result
    data = result["data"]["updateCharacter"]
    assert data["name"] == "New Name"
    assert data["aliases"] is None
    assert data["description"] is None
    assert data["isFavourite"] is False


def test_update_character_bumps_updated_at(client, db_session, sample_project):
    # The MCP's expected_updated_at conflict check relies on this changing.
    existing = Character(project_id=sample_project.id, name="Stamp Test")
    db_session.add(existing)
    db_session.commit()
    db_session.refresh(existing)
    before = existing.updated_at

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: CharacterUpdateInput!) {
          updateCharacter(id: $id, input: $input) { updatedAt }
        }
        """,
        {"id": existing.id, "input": {"name": "Stamp Test", "description": "changed"}},
    )
    assert "errors" not in result
    db_session.refresh(existing)
    assert existing.updated_at > before


def test_update_character_portrait_skip_if_none(client, db_session, sample_project):
    existing = Character(project_id=sample_project.id, name="Portrait Test", portrait_x=10.0)
    db_session.add(existing)
    db_session.commit()
    db_session.refresh(existing)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: CharacterUpdateInput!) {
          updateCharacter(id: $id, input: $input) { portraitX portraitY }
        }
        """,
        {"id": existing.id, "input": {"name": "Portrait Test", "portraitY": 30.0}},
    )
    assert "errors" not in result
    data = result["data"]["updateCharacter"]
    assert data["portraitX"] == 10.0  # untouched -- omitted from input
    assert data["portraitY"] == 30.0  # explicitly provided


def test_update_character_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: CharacterUpdateInput!) {
          updateCharacter(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"name": "X"}},
    )
    assert "errors" in result
    assert "Character 999999 not found" in result["errors"][0]["message"]


def test_delete_character(client, db_session, sample_character):
    result = _graphql(
        client,
        "mutation($id: ID!) { deleteCharacter(id: $id) }",
        {"id": sample_character.id},
    )
    assert "errors" not in result
    assert result["data"]["deleteCharacter"] is True
    assert db_session.get(Character, sample_character.id) is None


def test_delete_character_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteCharacter(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Character 999999 not found" in result["errors"][0]["message"]
