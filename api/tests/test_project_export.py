"""Tests for the project Markdown zip export."""

import io
import zipfile

from models import Book, Chapter, Character, LoreDocument, LoreFolder, Project


def _setup_project(client, db_session) -> int:
    # Project/Book/Chapter/Character are created directly via the ORM, not
    # REST -- those write endpoints were retired once the frontend/MCP fully
    # migrated to GraphQL (archive/graphql-poc-proposal.md). This
    # test only needs *some* data to exist for export to pick up, not to
    # exercise the REST write paths themselves. Same pattern already used
    # below for lore folders/documents.
    project = Project(title="Test World", description="A test project")
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    project_id = project.id

    book = Book(title="First Book", project_id=project_id, synopsis="It begins.")
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)

    db_session.add(
        Chapter(
            title="The Start",
            sequence=1,
            book_id=book.id,
            content="# The Start\n\nOnce upon a time.",
            word_count=4,
        )
    )
    db_session.commit()

    folder = LoreFolder(name="Places", project_id=project_id)
    db_session.add(folder)
    db_session.commit()
    db_session.refresh(folder)

    db_session.add_all(
        [
            LoreDocument(
                title="The Keep",
                project_id=project_id,
                folder_id=folder.id,
                content="A tall keep.",
            ),
            LoreDocument(title="Root Doc", project_id=project_id, content="At the root."),
        ]
    )
    db_session.commit()

    db_session.add(
        Character(
            name="Alice Example",
            project_id=project_id,
            aliases="Al",
            description="The protagonist.",
        )
    )
    db_session.commit()
    return project_id


def test_export_project_markdown(client, db_session):
    project_id = _setup_project(client, db_session)

    response = client.get(f"/api/v1/exports/project/{project_id}/markdown")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        names = set(zf.namelist())
        assert names == {
            "project.md",
            "books/first-book/synopsis.md",
            "books/first-book/01-the-start.md",
            "lore/places/the-keep.md",
            "lore/root-doc.md",
            "characters/alice-example.md",
        }
        assert "Once upon a time." in zf.read("books/first-book/01-the-start.md").decode()
        assert "A test project" in zf.read("project.md").decode()

        character_md = zf.read("characters/alice-example.md").decode()
        assert "# Alice Example" in character_md
        assert "**Aliases:** Al" in character_md
        assert "The protagonist." in character_md


def test_export_project_duplicate_titles_disambiguated(client, db_session):
    project = Project(title="Dupes")
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    project_id = project.id
    db_session.add_all(
        [
            LoreDocument(title="Same Name", project_id=project_id, content="x"),
            LoreDocument(title="Same Name", project_id=project_id, content="x"),
        ]
    )
    db_session.commit()

    response = client.get(f"/api/v1/exports/project/{project_id}/markdown")
    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        names = sorted(n for n in zf.namelist() if n.startswith("lore/"))
        assert names == ["lore/same-name-2.md", "lore/same-name.md"]


def test_export_missing_project_404(client):
    assert client.get("/api/v1/exports/project/999999/markdown").status_code == 404
