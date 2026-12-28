"""Tests for the BookCharacter/ChapterCharacter GraphQL queries and
mutations (Phase 10 -- see archive/graphql-poc-proposal.md
"Phase 10: Book/Chapter Character relationships").

Scoped to the real, live REST surface only -- routes/book_characters.py's
generic /book-characters/* router turned out to be dead code (zero
callers anywhere, confirmed by grep), so it has no GraphQL equivalent
here; the real BookCharacter surface is routes/books.py's book-scoped
endpoints. Reuses the same local `_graphql` helper pattern as the other
test_graphql_*.py files.
"""

from models import BookCharacter, Chapter, ChapterCharacter, Character


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


# ── BookCharacter ────────────────────────────────────────────────────────


def test_book_characters_list(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Alice")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)

    link = BookCharacter(book_id=sample_book.id, character_id=character.id, role="protagonist")
    db_session.add(link)
    db_session.commit()

    result = _graphql(
        client,
        "query($bookId: ID!) { bookCharacters(bookId: $bookId) { id characterId role } }",
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    items = result["data"]["bookCharacters"]
    assert len(items) == 1
    assert items[0]["characterId"] == str(character.id)
    assert items[0]["role"] == "protagonist"


def test_add_character_to_book(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Bob")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)

    result = _graphql(
        client,
        """
        mutation($bookId: ID!, $input: AddCharacterToBookInput!) {
          addCharacterToBook(bookId: $bookId, input: $input) { id role notes characterId }
        }
        """,
        {"bookId": sample_book.id, "input": {"characterId": character.id, "role": "character"}},
    )
    assert "errors" not in result
    data = result["data"]["addCharacterToBook"]
    assert data["role"] == "character"
    assert data["characterId"] == str(character.id)


def test_add_character_to_book_duplicate_rejected(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Carl")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)
    db_session.add(BookCharacter(book_id=sample_book.id, character_id=character.id))
    db_session.commit()

    result = _graphql(
        client,
        """
        mutation($bookId: ID!, $input: AddCharacterToBookInput!) {
          addCharacterToBook(bookId: $bookId, input: $input) { id }
        }
        """,
        {"bookId": sample_book.id, "input": {"characterId": character.id}},
    )
    assert "errors" in result
    assert "already associated" in result["errors"][0]["message"]


def test_add_character_to_book_not_found(client, sample_book):
    result = _graphql(
        client,
        """
        mutation($bookId: ID!, $input: AddCharacterToBookInput!) {
          addCharacterToBook(bookId: $bookId, input: $input) { id }
        }
        """,
        {"bookId": sample_book.id, "input": {"characterId": 999999}},
    )
    assert "errors" in result
    assert "Character 999999 not found" in result["errors"][0]["message"]


def test_update_book_character_role_full_replace(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Dana")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)
    link = BookCharacter(
        book_id=sample_book.id, character_id=character.id, role="old role", notes="old notes"
    )
    db_session.add(link)
    db_session.commit()

    # notes omitted -> full-replace clears it, matching REST's
    # update_book_character exactly (not skip-if-none).
    result = _graphql(
        client,
        """
        mutation($bookId: ID!, $characterId: ID!, $input: UpdateBookCharacterRoleInput!) {
          updateBookCharacterRole(bookId: $bookId, characterId: $characterId, input: $input) {
            role notes
          }
        }
        """,
        {
            "bookId": sample_book.id,
            "characterId": character.id,
            "input": {"role": "new role"},
        },
    )
    assert "errors" not in result
    data = result["data"]["updateBookCharacterRole"]
    assert data["role"] == "new role"
    assert data["notes"] is None


def test_update_book_character_role_not_found(client, sample_book):
    result = _graphql(
        client,
        """
        mutation($bookId: ID!, $characterId: ID!, $input: UpdateBookCharacterRoleInput!) {
          updateBookCharacterRole(bookId: $bookId, characterId: $characterId, input: $input) { id }
        }
        """,
        {"bookId": sample_book.id, "characterId": 999999, "input": {"role": "x"}},
    )
    assert "errors" in result
    assert "Book-character relationship not found" in result["errors"][0]["message"]


def test_remove_character_from_book(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Eve")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)
    link = BookCharacter(book_id=sample_book.id, character_id=character.id)
    db_session.add(link)
    db_session.commit()
    db_session.refresh(link)
    link_id = link.id

    result = _graphql(
        client,
        "mutation($bookId: ID!, $characterId: ID!) { removeCharacterFromBook(bookId: $bookId, characterId: $characterId) }",
        {"bookId": sample_book.id, "characterId": character.id},
    )
    assert "errors" not in result
    assert result["data"]["removeCharacterFromBook"] is True
    assert db_session.get(BookCharacter, link_id) is None


def test_remove_character_from_book_not_found(client, sample_book):
    result = _graphql(
        client,
        "mutation($bookId: ID!, $characterId: ID!) { removeCharacterFromBook(bookId: $bookId, characterId: $characterId) }",
        {"bookId": sample_book.id, "characterId": 999999},
    )
    assert "errors" in result
    assert "Book-character relationship not found" in result["errors"][0]["message"]


# ── ChapterCharacter ─────────────────────────────────────────────────────


def test_chapter_characters_list(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Finn")
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    db_session.add_all([character, chapter])
    db_session.commit()
    db_session.refresh(character)
    db_session.refresh(chapter)

    link = ChapterCharacter(chapter_id=chapter.id, character_id=character.id, notes="cameo")
    db_session.add(link)
    db_session.commit()

    result = _graphql(
        client,
        "query($chapterId: ID!) { chapterCharacters(chapterId: $chapterId) { id characterId notes } }",
        {"chapterId": chapter.id},
    )
    assert "errors" not in result
    items = result["data"]["chapterCharacters"]
    assert len(items) == 1
    assert items[0]["characterId"] == str(character.id)
    assert items[0]["notes"] == "cameo"


def test_chapter_characters_batch(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Gwen")
    ch1 = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    ch2 = Chapter(book_id=sample_book.id, sequence=2, title="Two", word_count=0)
    db_session.add_all([character, ch1, ch2])
    db_session.commit()
    db_session.refresh(character)
    db_session.refresh(ch1)
    db_session.refresh(ch2)

    db_session.add_all(
        [
            ChapterCharacter(chapter_id=ch1.id, character_id=character.id),
            ChapterCharacter(chapter_id=ch2.id, character_id=character.id),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($ids: [ID!]!) { chapterCharactersBatch(chapterIds: $ids) { id chapterId } }",
        {"ids": [ch1.id, ch2.id]},
    )
    assert "errors" not in result
    items = result["data"]["chapterCharactersBatch"]
    assert {i["chapterId"] for i in items} == {str(ch1.id), str(ch2.id)}


def test_add_character_to_chapter(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Hank")
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    db_session.add_all([character, chapter])
    db_session.commit()
    db_session.refresh(character)
    db_session.refresh(chapter)

    result = _graphql(
        client,
        """
        mutation($input: AddCharacterToChapterInput!) {
          addCharacterToChapter(input: $input) { id chapterId characterId notes }
        }
        """,
        {"input": {"chapterId": chapter.id, "characterId": character.id, "notes": "brief"}},
    )
    assert "errors" not in result
    data = result["data"]["addCharacterToChapter"]
    assert data["chapterId"] == str(chapter.id)
    assert data["notes"] == "brief"


def test_add_character_to_chapter_duplicate_rejected(
    client, db_session, sample_project, sample_book
):
    character = Character(project_id=sample_project.id, name="Ivy")
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    db_session.add_all([character, chapter])
    db_session.commit()
    db_session.refresh(character)
    db_session.refresh(chapter)
    db_session.add(ChapterCharacter(chapter_id=chapter.id, character_id=character.id))
    db_session.commit()

    result = _graphql(
        client,
        """
        mutation($input: AddCharacterToChapterInput!) {
          addCharacterToChapter(input: $input) { id }
        }
        """,
        {"input": {"chapterId": chapter.id, "characterId": character.id}},
    )
    assert "errors" in result
    assert "already associated" in result["errors"][0]["message"]


def test_add_character_to_chapter_chapter_not_found(client, db_session, sample_project):
    character = Character(project_id=sample_project.id, name="Jill")
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)

    result = _graphql(
        client,
        """
        mutation($input: AddCharacterToChapterInput!) {
          addCharacterToChapter(input: $input) { id }
        }
        """,
        {"input": {"chapterId": 999999, "characterId": character.id}},
    )
    assert "errors" in result
    assert "Chapter 999999 not found" in result["errors"][0]["message"]


def test_remove_character_from_chapter(client, db_session, sample_project, sample_book):
    character = Character(project_id=sample_project.id, name="Kim")
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    db_session.add_all([character, chapter])
    db_session.commit()
    db_session.refresh(character)
    db_session.refresh(chapter)
    link = ChapterCharacter(chapter_id=chapter.id, character_id=character.id)
    db_session.add(link)
    db_session.commit()
    db_session.refresh(link)
    link_id = link.id

    result = _graphql(
        client,
        "mutation($chapterId: ID!, $characterId: ID!) { removeCharacterFromChapter(chapterId: $chapterId, characterId: $characterId) }",
        {"chapterId": chapter.id, "characterId": character.id},
    )
    assert "errors" not in result
    assert result["data"]["removeCharacterFromChapter"] is True
    assert db_session.get(ChapterCharacter, link_id) is None


def test_remove_character_from_chapter_not_found(client, sample_book, db_session, sample_project):
    chapter = Chapter(book_id=sample_book.id, sequence=1, title="One", word_count=0)
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)

    result = _graphql(
        client,
        "mutation($chapterId: ID!, $characterId: ID!) { removeCharacterFromChapter(chapterId: $chapterId, characterId: $characterId) }",
        {"chapterId": chapter.id, "characterId": 999999},
    )
    assert "errors" in result
    assert "Chapter-character relationship not found" in result["errors"][0]["message"]
