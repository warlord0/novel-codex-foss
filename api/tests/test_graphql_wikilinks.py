"""Tests for the wikilinkTargets GraphQL query (see
docs/architecture/wiki-links-and-editor-plan.md).

The unified id/title lookup index across lore documents, characters, and
chapters that's never existed before -- powers both render-time [[...]]
resolution and editor autocomplete. Deliberately unbounded (no limit/skip
in the schema), so these tests confirm a project with more than a
plausible default page size of each type still returns everything.
"""

from models import Book, Chapter, Character, LoreDocument


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


_QUERY = """
query($projectId: ID!) {
  wikilinkTargets(projectId: $projectId) {
    loreDocuments { id title }
    characters { id name }
    chapters { id title bookId }
  }
}
"""


def test_wikilink_targets_empty_project(client, sample_project):
    result = _graphql(client, _QUERY, {"projectId": sample_project.id})
    assert "errors" not in result
    data = result["data"]["wikilinkTargets"]
    assert data == {"loreDocuments": [], "characters": [], "chapters": []}


def test_wikilink_targets_populated_project(
    client, db_session, sample_project, sample_book, sample_chapter, sample_character
):
    lore_doc = LoreDocument(
        project_id=sample_project.id, title="Anti-Dave Ordnance Doctrine", content="x"
    )
    db_session.add(lore_doc)
    db_session.commit()
    db_session.refresh(lore_doc)

    result = _graphql(client, _QUERY, {"projectId": sample_project.id})
    assert "errors" not in result
    data = result["data"]["wikilinkTargets"]

    assert data["loreDocuments"] == [
        {"id": str(lore_doc.id), "title": "Anti-Dave Ordnance Doctrine"}
    ]
    assert data["characters"] == [{"id": str(sample_character.id), "name": sample_character.name}]
    assert data["chapters"] == [
        {"id": str(sample_chapter.id), "title": sample_chapter.title, "bookId": str(sample_book.id)}
    ]


def test_wikilink_targets_scoped_to_project(client, db_session, sample_project):
    other_project_lore = LoreDocument(project_id=999999, title="Other Project Doc", content="x")
    db_session.add(other_project_lore)
    db_session.commit()

    result = _graphql(client, _QUERY, {"projectId": sample_project.id})
    assert "errors" not in result
    assert result["data"]["wikilinkTargets"]["loreDocuments"] == []


def test_wikilink_targets_not_truncated_past_a_plausible_default_page_size(
    client, db_session, sample_project
):
    """No limit/skip in the schema -- confirms a project with more than a
    plausible REST-era default page size (100) of each type still returns
    everything, the exact bug class this query exists to avoid."""
    count = 150
    for i in range(count):
        db_session.add(LoreDocument(project_id=sample_project.id, title=f"Doc {i}", content="x"))
        db_session.add(Character(project_id=sample_project.id, name=f"Character {i}"))
    db_session.commit()

    result = _graphql(client, _QUERY, {"projectId": sample_project.id})
    assert "errors" not in result
    data = result["data"]["wikilinkTargets"]
    assert len(data["loreDocuments"]) == count
    assert len(data["characters"]) == count


def test_wikilink_targets_chapters_scoped_via_book(
    client, db_session, sample_project, sample_book, sample_chapter
):
    """Chapters have no project_id column -- confirms the Book join scopes
    correctly rather than leaking chapters from other projects' books."""
    other_project_book = Book(title="Other Book", project_id=999999, word_count=0)
    db_session.add(other_project_book)
    db_session.commit()
    db_session.refresh(other_project_book)
    other_chapter = Chapter(
        book_id=other_project_book.id, sequence=1, title="Other Chapter", content="x", word_count=1
    )
    db_session.add(other_chapter)
    db_session.commit()

    result = _graphql(client, _QUERY, {"projectId": sample_project.id})
    assert "errors" not in result
    chapter_ids = {c["id"] for c in result["data"]["wikilinkTargets"]["chapters"]}
    assert chapter_ids == {str(sample_chapter.id)}
