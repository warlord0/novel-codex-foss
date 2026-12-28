"""Tests for published edition/version control (docs/architecture/
edition-control-proposal.md). Bite 3: createEdition mutation + editions
query -- writing the append-only manifest from live state.
"""

from models import Act, Chapter, Edition


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


CREATE_EDITION = """
mutation($bookId: ID!, $input: EditionCreateInput!) {
  createEdition(bookId: $bookId, input: $input) {
    id
    bookId
    editionNumber
    label
    notes
    createdAt
  }
}
"""

EDITIONS_QUERY = """
query($bookId: ID!) {
  editions(bookId: $bookId) { id editionNumber label }
}
"""


def test_create_edition_defaults_to_number_one(client, sample_book):
    result = _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    assert "errors" not in result
    data = result["data"]["createEdition"]
    assert data["editionNumber"] == 1
    assert data["bookId"] == str(sample_book.id)
    assert data["label"] is None
    assert data["createdAt"] is not None


def test_create_edition_auto_increments(client, sample_book):
    first = _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    second = _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    assert first["data"]["createEdition"]["editionNumber"] == 1
    assert second["data"]["createEdition"]["editionNumber"] == 2


def test_create_edition_explicit_number(client, sample_book):
    result = _graphql(
        client,
        CREATE_EDITION,
        {"bookId": sample_book.id, "input": {"editionNumber": 5, "label": "Anniversary"}},
    )
    data = result["data"]["createEdition"]
    assert data["editionNumber"] == 5
    assert data["label"] == "Anniversary"


def test_create_edition_rejects_duplicate_number(client, sample_book):
    _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {"editionNumber": 1}})
    result = _graphql(
        client, CREATE_EDITION, {"bookId": sample_book.id, "input": {"editionNumber": 1}}
    )
    assert "errors" in result
    assert "already has an edition numbered 1" in result["errors"][0]["message"]


def test_create_edition_same_number_different_books_allowed(client, db_session, sample_project):
    from models import Book

    book_a = Book(title="Book A", project_id=sample_project.id)
    book_b = Book(title="Book B", project_id=sample_project.id)
    db_session.add_all([book_a, book_b])
    db_session.commit()

    result_a = _graphql(
        client, CREATE_EDITION, {"bookId": book_a.id, "input": {"editionNumber": 1}}
    )
    result_b = _graphql(
        client, CREATE_EDITION, {"bookId": book_b.id, "input": {"editionNumber": 1}}
    )
    assert "errors" not in result_a
    assert "errors" not in result_b


def test_create_edition_not_found(client):
    result = _graphql(client, CREATE_EDITION, {"bookId": 999999, "input": {}})
    assert "errors" in result
    assert "Book 999999 not found" in result["errors"][0]["message"]


def test_create_edition_does_not_touch_front_matter(client, db_session, sample_project):
    """An edition snapshots the manuscript (chapters/acts), not front
    matter -- creating one must not fail or need to know anything about
    synopsis/dedication, even when they're set."""
    from models import Book

    book = Book(
        title="The Risen Giant",
        project_id=sample_project.id,
        synopsis="A tale of ash and iron.",
        dedication="For M.",
    )
    db_session.add(book)
    db_session.commit()

    result = _graphql(client, CREATE_EDITION, {"bookId": book.id, "input": {}})
    assert "errors" not in result


def test_create_edition_writes_chapter_and_act_manifest(client, db_session, sample_book):
    act = Act(book_id=sample_book.id, title="Act One", sequence=1, starts_at_chapter=1)
    db_session.add(act)
    ch1 = Chapter(book_id=sample_book.id, sequence=1, title="Chapter One", word_count=100)
    ch2 = Chapter(book_id=sample_book.id, sequence=2, title="Chapter Two", word_count=200)
    db_session.add_all([ch1, ch2])
    db_session.commit()

    result = _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    edition_id = int(result["data"]["createEdition"]["id"])

    edition = db_session.get(Edition, edition_id)
    manifest_chapters = sorted(edition.chapters, key=lambda c: c.sequence)
    assert [c.title for c in manifest_chapters] == ["Chapter One", "Chapter Two"]
    assert [c.chapter_id for c in manifest_chapters] == [ch1.id, ch2.id]
    assert [c.word_count for c in manifest_chapters] == [100, 200]

    assert len(edition.acts) == 1
    assert edition.acts[0].title == "Act One"
    assert edition.acts[0].starts_at_chapter == 1


def test_create_edition_with_no_chapters_writes_empty_manifest(client, sample_book):
    """An edition of a book with no chapters yet is legal -- just an empty manifest."""
    result = _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    assert "errors" not in result


def test_editions_query_ordered_newest_first(client, sample_book):
    _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})
    _graphql(client, CREATE_EDITION, {"bookId": sample_book.id, "input": {}})

    result = _graphql(client, EDITIONS_QUERY, {"bookId": sample_book.id})
    numbers = [e["editionNumber"] for e in result["data"]["editions"]]
    assert numbers == [3, 2, 1]


def test_editions_query_scoped_to_book(client, db_session, sample_project):
    from models import Book

    book_a = Book(title="Book A", project_id=sample_project.id)
    book_b = Book(title="Book B", project_id=sample_project.id)
    db_session.add_all([book_a, book_b])
    db_session.commit()

    _graphql(client, CREATE_EDITION, {"bookId": book_a.id, "input": {}})

    result = _graphql(client, EDITIONS_QUERY, {"bookId": book_b.id})
    assert result["data"]["editions"] == []
