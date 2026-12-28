"""Tests for the Series GraphQL queries and mutations (Phase 6 -- see
archive/graphql-poc-proposal.md "Phase 6: Project + Series +
Book"). Series sits between Project and Book in the entity hierarchy;
added after Book because the frontend's existing GraphQL usage made the
gap obvious, not planned from the start.

Reuses the same `_graphql` helper pattern as test_graphql_books.py --
kept local rather than shared, matching that file's own precedent of one
self-contained module per domain.
"""

from models import Series


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    # See test_graphql_books.py's _graphql for why both 200 and 400 are
    # valid: Series!/Boolean!-returning mutations 400 on not-found errors
    # via GraphQL's null-propagation rule, same as Project/Book.
    assert response.status_code in (200, 400)
    return response.json()


def test_series_list(client, db_session, sample_project):
    series = Series(project_id=sample_project.id, title="The Ridge Chronicles", genres="Action")
    db_session.add(series)
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { seriesList(projectId: $projectId) { id title genres } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    items = result["data"]["seriesList"]
    assert len(items) == 1
    assert items[0]["title"] == "The Ridge Chronicles"
    assert items[0]["genres"] == "Action"


def test_series_list_search_filter(client, db_session, sample_project):
    matching = Series(project_id=sample_project.id, title="Dragon Saga")
    other = Series(project_id=sample_project.id, title="Ocean Tales")
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        'query($projectId: ID!) { seriesList(projectId: $projectId, search: "dragon") { title } }',
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    titles = [s["title"] for s in result["data"]["seriesList"]]
    assert titles == ["Dragon Saga"]


def test_series_single(client, db_session, sample_project):
    s = Series(project_id=sample_project.id, title="Solo Series", rating="18+")
    db_session.add(s)
    db_session.commit()
    db_session.refresh(s)

    result = _graphql(
        client,
        "query($id: ID!) { series(id: $id) { id title rating projectId createdAt } }",
        {"id": s.id},
    )
    assert "errors" not in result
    data = result["data"]["series"]
    assert data["id"] == str(s.id)
    assert data["title"] == "Solo Series"
    assert data["rating"] == "18+"
    assert data["projectId"] == str(sample_project.id)
    assert data["createdAt"] is not None


def test_series_not_found(client):
    result = _graphql(client, "{ series(id: 999999) { id } }")
    assert "errors" not in result
    assert result["data"]["series"] is None


def test_series_list_search_filters_by_title(client, db_session, sample_project):
    """seriesList(search:) -- the dedicated searchSeriesByTitle field was
    retired as a byte-for-byte duplicate resolver (tool-surface audit, see
    archive/graphql-poc-proposal.md); this is the one query field
    MCP's search_series_by_title now calls."""
    matching = Series(project_id=sample_project.id, title="The Coronation Saga")
    other = Series(project_id=sample_project.id, title="Unrelated")
    db_session.add_all([matching, other])
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!, $search: String!) {
          seriesList(projectId: $projectId, search: $search) { title }
        }
        """,
        {"projectId": sample_project.id, "search": "coronation"},
    )
    assert "errors" not in result
    titles = [s["title"] for s in result["data"]["seriesList"]]
    assert titles == ["The Coronation Saga"]


def test_create_series(client, sample_project):
    result = _graphql(
        client,
        """
        mutation($input: SeriesCreateInput!) {
          createSeries(input: $input) { id title description genres rating }
        }
        """,
        {
            "input": {
                "projectId": sample_project.id,
                "title": "New Series",
                "description": "A saga",
                "genres": "Fantasy",
                "rating": "13-17",
            }
        },
    )
    assert "errors" not in result
    data = result["data"]["createSeries"]
    assert data["title"] == "New Series"
    assert data["description"] == "A saga"
    assert data["genres"] == "Fantasy"
    assert data["rating"] == "13-17"


def test_update_series_skip_if_none(client, db_session, sample_project):
    s = Series(
        project_id=sample_project.id,
        title="Old Title",
        description="Old description",
        genres="Horror",
    )
    db_session.add(s)
    db_session.commit()
    db_session.refresh(s)

    # description/genres omitted -> unlike Book, these are skip-if-none
    # for every field here, so they stay untouched, not cleared.
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: SeriesUpdateInput!) {
          updateSeries(id: $id, input: $input) { title description genres }
        }
        """,
        {"id": s.id, "input": {"title": "New Title"}},
    )
    assert "errors" not in result
    data = result["data"]["updateSeries"]
    assert data["title"] == "New Title"
    assert data["description"] == "Old description"
    assert data["genres"] == "Horror"


def test_update_series_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $input: SeriesUpdateInput!) {
          updateSeries(id: $id, input: $input) { id }
        }
        """,
        {"id": 999999, "input": {"title": "X"}},
    )
    assert "errors" in result
    assert "Series 999999 not found" in result["errors"][0]["message"]


def test_delete_series(client, db_session, sample_project):
    s = Series(project_id=sample_project.id, title="Doomed Series")
    db_session.add(s)
    db_session.commit()
    db_session.refresh(s)

    result = _graphql(client, "mutation($id: ID!) { deleteSeries(id: $id) }", {"id": s.id})
    assert "errors" not in result
    assert result["data"]["deleteSeries"] is True
    assert db_session.get(Series, s.id) is None


def test_delete_series_not_found(client):
    result = _graphql(client, "mutation($id: ID!) { deleteSeries(id: $id) }", {"id": 999999})
    assert "errors" in result
    assert "Series 999999 not found" in result["errors"][0]["message"]
