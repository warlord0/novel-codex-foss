"""Tests for the Project/Book GraphQL queries and mutations (Phase 6 --
see archive/graphql-poc-proposal.md "Phase 6: Project + Book").

First GraphQL test file in this suite -- conftest.py's disable_embeddings
fixture already anticipated this (see its docstring). Uses the trailing
slash on /graphql/ directly rather than relying on redirect-following,
matching the note in the proposal doc about curl needing it explicitly.

Unlike Lore's Phase 2 mutation tests (which had to exercise a disposable
folder against real project data, since GraphQL had no test-DB isolation
yet), these mutation tests run against the fully isolated in-memory test
database like every other test here -- the DBSessionExtension test-session
patch added in conftest.py's client fixture (found while writing this
domain's read-only tests) means that gap no longer exists.
"""

from models import Book, Series


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    # Ariadne returns 200 when a nullable field's resolver errors (e.g.
    # Query.project(id) -> Project) but 400 when a non-null field's
    # resolver errors (every mutation here returns Project!/Book!/
    # Boolean!, per GraphQL's null-propagation-to-root rule for
    # non-nullable fields) -- confirmed live, not assumed, since this is
    # the first automated test to exercise a not-found GraphQL mutation
    # at all. Both are valid GraphQL responses with a populated `errors`
    # array; individual tests assert on that, not on status code.
    assert response.status_code in (200, 400)
    return response.json()


def test_projects_list(client, sample_project):
    result = _graphql(client, "{ projects { id title description } }")
    assert "errors" not in result
    ids = [p["id"] for p in result["data"]["projects"]]
    assert str(sample_project.id) in ids


def test_project_single(client, sample_project):
    result = _graphql(
        client,
        "query($id: ID!) { project(id: $id) { id title description createdAt } }",
        {"id": sample_project.id},
    )
    assert "errors" not in result
    data = result["data"]["project"]
    assert data["id"] == str(sample_project.id)
    assert data["title"] == "Test Project"
    assert data["description"] == "A test project"
    assert data["createdAt"] is not None


def test_project_not_found(client):
    result = _graphql(client, "{ project(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["project"] is None


def test_books_list_with_series_and_project(client, db_session, sample_project, sample_book):
    series = Series(project_id=sample_project.id, title="Test Series")
    db_session.add(series)
    db_session.commit()
    db_session.refresh(series)

    sample_book.series_id = series.id
    sample_book.series_number = 1
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!) {
          books(projectId: $projectId) {
            id
            title
            seriesTitle
            seriesNumber
            project { id title }
          }
        }
        """,
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    books = result["data"]["books"]
    assert len(books) == 1
    assert books[0]["title"] == "Test Book"
    assert books[0]["seriesTitle"] == "Test Series"
    assert books[0]["seriesNumber"] == 1
    assert books[0]["project"]["id"] == str(sample_project.id)
    assert books[0]["project"]["title"] == "Test Project"


def test_books_list_without_series(client, sample_project, sample_book):
    result = _graphql(
        client,
        "query($projectId: ID!) { books(projectId: $projectId) { id seriesTitle } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    books = result["data"]["books"]
    assert len(books) == 1
    assert books[0]["seriesTitle"] is None


def test_books_search_filter(client, db_session, sample_project):
    matching = Book(title="Dragon's Fire", project_id=sample_project.id, word_count=0)
    other = Book(title="Ocean Tide", project_id=sample_project.id, word_count=0)
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        'query($projectId: ID!) { books(projectId: $projectId, search: "dragon") { title } }',
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    titles = [b["title"] for b in result["data"]["books"]]
    assert titles == ["Dragon's Fire"]


def test_book_single(client, sample_book):
    result = _graphql(
        client,
        "query($id: ID!) { book(id: $id) { id title wordCount publishToWeb } }",
        {"id": sample_book.id},
    )
    assert "errors" not in result
    data = result["data"]["book"]
    assert data["id"] == str(sample_book.id)
    assert data["title"] == "Test Book"
    assert data["wordCount"] == 0
    assert data["publishToWeb"] is False


def test_book_not_found(client):
    result = _graphql(client, "{ book(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["book"] is None


def test_books_search_filters_by_title(client, db_session, sample_project):
    """books(search:) -- the dedicated searchBooksByTitle field was retired
    as a byte-for-byte duplicate resolver (tool-surface audit, see
    archive/graphql-poc-proposal.md); this is the one query field
    MCP's search_books_by_title now calls."""
    matching = Book(title="The Ridge Action", project_id=sample_project.id, word_count=0)
    other = Book(title="Unrelated", project_id=sample_project.id, word_count=0)
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!, $search: String!) {
          books(projectId: $projectId, search: $search) { title }
        }
        """,
        {"projectId": sample_project.id, "search": "ridge"},
    )
    assert "errors" not in result
    titles = [b["title"] for b in result["data"]["books"]]
    assert titles == ["The Ridge Action"]


# ── Mutations ─────────────────────────────────────────────────────────────


def test_create_project(client):
    result = _graphql(
        client,
        """
        mutation($input: ProjectCreateInput!) {
          createProject(input: $input) { id title description }
        }
        """,
        {"input": {"title": "New Project", "description": "A new one"}},
    )
    assert "errors" not in result
    data = result["data"]["createProject"]
    assert data["title"] == "New Project"
    assert data["description"] == "A new one"


def test_update_project_full_replace(client, sample_project):
    # REST's update_project always overwrites both fields, including
    # clearing description to null when omitted -- not a partial update.
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ProjectUpdateInput!) {
          updateProject(id: $id, input: $input) { id title description }
        }
        """,
        {"id": sample_project.id, "input": {"title": "Renamed"}},
    )
    assert "errors" not in result
    data = result["data"]["updateProject"]
    assert data["title"] == "Renamed"
    assert data["description"] is None


def test_update_project_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ProjectUpdateInput!) {
          updateProject(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"title": "X"}},
    )
    assert "errors" in result
    assert "Project 999999 not found" in result["errors"][0]["message"]


def test_delete_project(client, db_session, sample_project):
    result = _graphql(
        client,
        "mutation($id: ID!) { deleteProject(id: $id) }",
        {"id": sample_project.id},
    )
    assert "errors" not in result
    assert result["data"]["deleteProject"] is True
    assert db_session.get(type(sample_project), sample_project.id) is None


def test_delete_project_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteProject(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Project 999999 not found" in result["errors"][0]["message"]


def test_create_book_defaults(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: BookCreateInput!) {
          createBook(input: $input) { id title wordCount publishToWeb project { id } }
        }
        """,
        {"input": {"projectId": sample_project.id, "title": "Brand New Book"}},
    )
    assert "errors" not in result
    data = result["data"]["createBook"]
    assert data["title"] == "Brand New Book"
    assert data["wordCount"] == 0
    assert data["publishToWeb"] is False
    assert data["project"]["id"] == str(sample_project.id)


def test_create_book_full_fields(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: BookCreateInput!) {
          createBook(input: $input) {
            title synopsis wordCount seriesNumber publishToWeb genres
          }
        }
        """,
        {
            "input": {
                "projectId": sample_project.id,
                "title": "Full Book",
                "synopsis": "A tale",
                "wordCount": 5000,
                "seriesNumber": 2,
                "publishToWeb": True,
                "genres": "Fantasy",
            }
        },
    )
    assert "errors" not in result
    data = result["data"]["createBook"]
    assert data["synopsis"] == "A tale"
    assert data["wordCount"] == 5000
    assert data["seriesNumber"] == 2
    assert data["publishToWeb"] is True
    assert data["genres"] == "Fantasy"


def test_create_book_published_date_input(client, sample_project):
    # Regression test: the DateTime scalar (api/graphql_app/resolvers.py)
    # originally had no value_parser, so an input DateTime string arrived
    # unparsed and crashed SQLAlchemy at flush time ("SQLite DateTime type
    # only accepts Python datetime and date objects") -- found live via
    # curl while wiring up MCP's create_book/update_book, which are the
    # first real callers to ever set publishedDate on a mutation.
    result = _graphql(
        client,
        """
        mutation($input: BookCreateInput!) {
          createBook(input: $input) { publishedDate }
        }
        """,
        {
            "input": {
                "projectId": sample_project.id,
                "title": "Dated Book",
                "publishedDate": "2026-01-15T00:00:00",
            }
        },
    )
    assert "errors" not in result
    assert result["data"]["createBook"]["publishedDate"] == "2026-01-15T00:00:00"


def test_update_book_always_overwrites_metadata(client, db_session, sample_project):
    existing = Book(
        title="Old Title",
        synopsis="Old synopsis",
        project_id=sample_project.id,
        word_count=100,
        series_number=3,
    )
    db_session.add(existing)
    db_session.commit()
    db_session.refresh(existing)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: BookUpdateInput!) {
          updateBook(id: $id, input: $input) {
            title synopsis wordCount seriesNumber
          }
        }
        """,
        # synopsis omitted -> always-overwrite field clears to null;
        # wordCount/seriesNumber omitted -> skip-if-none fields untouched.
        {"id": existing.id, "input": {"title": "New Title"}},
    )
    assert "errors" not in result
    data = result["data"]["updateBook"]
    assert data["title"] == "New Title"
    assert data["synopsis"] is None
    assert data["wordCount"] == 100
    assert data["seriesNumber"] == 3


def test_update_book_applies_provided_optional_fields(client, sample_book):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: BookUpdateInput!) {
          updateBook(id: $id, input: $input) { wordCount seriesNumber }
        }
        """,
        {
            "id": sample_book.id,
            "input": {"title": "Test Book", "wordCount": 42, "seriesNumber": 7},
        },
    )
    assert "errors" not in result
    data = result["data"]["updateBook"]
    assert data["wordCount"] == 42
    assert data["seriesNumber"] == 7


def test_update_book_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: BookUpdateInput!) {
          updateBook(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"title": "X"}},
    )
    assert "errors" in result
    assert "Book 999999 not found" in result["errors"][0]["message"]


def test_delete_book(client, db_session, sample_book):
    result = _graphql(
        client,
        "mutation($id: ID!) { deleteBook(id: $id) }",
        {"id": sample_book.id},
    )
    assert "errors" not in result
    assert result["data"]["deleteBook"] is True
    assert db_session.get(type(sample_book), sample_book.id) is None


def test_delete_book_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteBook(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Book 999999 not found" in result["errors"][0]["message"]
