"""Tests for the Act GraphQL queries and mutations (Phase 8 -- see
archive/graphql-poc-proposal.md "Phase 8: Act").

Small, flat domain -- no embeddings/FTS/uploads, no MCP tool surface at
all -- so unlike Character this is a single pass rather than several
bites. Reuses the same local `_graphql` helper pattern as the other
test_graphql_*.py files.
"""

from models import Act


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def test_acts_list_ordered_by_sequence(client, db_session, sample_book):
    second = Act(book_id=sample_book.id, title="Act Two", sequence=2, starts_at_chapter=10)
    first = Act(book_id=sample_book.id, title="Act One", sequence=1, starts_at_chapter=1)
    db_session.add_all([second, first])
    db_session.commit()

    result = _graphql(
        client,
        "query($bookId: ID!) { acts(bookId: $bookId) { id title sequence } }",
        {"bookId": sample_book.id},
    )
    assert "errors" not in result
    titles = [a["title"] for a in result["data"]["acts"]]
    assert titles == ["Act One", "Act Two"]


def test_acts_list_without_book_filter(client, db_session, sample_book):
    act = Act(book_id=sample_book.id, title="Solo Act", sequence=1, starts_at_chapter=1)
    db_session.add(act)
    db_session.commit()

    result = _graphql(client, "{ acts { id title } }")
    assert "errors" not in result
    titles = [a["title"] for a in result["data"]["acts"]]
    assert "Solo Act" in titles


def test_act_single(client, db_session, sample_book):
    act = Act(
        book_id=sample_book.id,
        title="Rising Action",
        sequence=1,
        starts_at_chapter=1,
        description="Where it gets going",
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    result = _graphql(
        client,
        "query($id: ID!) { act(id: $id) { id title bookId sequence startsAtChapter description } }",
        {"id": act.id},
    )
    assert "errors" not in result
    data = result["data"]["act"]
    assert data["title"] == "Rising Action"
    assert data["bookId"] == str(sample_book.id)
    assert data["startsAtChapter"] == 1
    assert data["description"] == "Where it gets going"


def test_act_not_found(client):
    result = _graphql(client, "{ act(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["act"] is None


def test_create_act(client, sample_book):
    result = _graphql(
        client,
        """
        mutation($input: ActCreateInput!) {
          createAct(input: $input) { id title sequence startsAtChapter description }
        }
        """,
        {
            "input": {
                "bookId": sample_book.id,
                "title": "New Act",
                "sequence": 1,
                "startsAtChapter": 1,
                "description": "Opening",
            }
        },
    )
    assert "errors" not in result
    data = result["data"]["createAct"]
    assert data["title"] == "New Act"
    assert data["startsAtChapter"] == 1
    assert data["description"] == "Opening"


def test_create_act_book_not_found(client):
    result = _graphql(
        client,
        """
        mutation($input: ActCreateInput!) {
          createAct(input: $input) { id }
        }
        """,
        {"input": {"bookId": 999999, "title": "X", "sequence": 1, "startsAtChapter": 1}},
    )
    assert "errors" in result
    assert "Book 999999 not found" in result["errors"][0]["message"]


def test_update_act_skip_if_none(client, db_session, sample_book):
    act = Act(
        book_id=sample_book.id,
        title="Old Title",
        sequence=1,
        starts_at_chapter=1,
        description="Old description",
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ActUpdateInput!) {
          updateAct(id: $id, input: $input) { title description sequence }
        }
        """,
        {"id": act.id, "input": {"title": "New Title"}},
    )
    assert "errors" not in result
    data = result["data"]["updateAct"]
    assert data["title"] == "New Title"
    assert data["description"] == "Old description"
    assert data["sequence"] == 1


def test_update_act_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: ActUpdateInput!) {
          updateAct(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"title": "X"}},
    )
    assert "errors" in result
    assert "Act 999999 not found" in result["errors"][0]["message"]


def test_delete_act(client, db_session, sample_book):
    act = Act(book_id=sample_book.id, title="Doomed Act", sequence=1, starts_at_chapter=1)
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    result = _graphql(client, "mutation($id: ID!) { deleteAct(id: $id) }", {"id": act.id})
    assert "errors" not in result
    assert result["data"]["deleteAct"] is True
    assert db_session.get(Act, act.id) is None


def test_delete_act_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteAct(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Act 999999 not found" in result["errors"][0]["message"]
