"""Tests for lore folder REST endpoints.

Only GET / survives here -- create/get-single/update/delete were retired
once the frontend and MCP fully migrated Lore to GraphQL
(archive/graphql-poc-proposal.md). GET / stays specifically as
the REST comparison baseline for api/scripts/graphql_benchmark.py.
"""


def test_get_lore_folders(client, sample_project, db_session):
    """Test retrieving all lore folders."""
    from models import LoreFolder

    folder = LoreFolder(
        project_id=sample_project.id,
        name="Test Folder",
        position=0,
    )
    db_session.add(folder)
    db_session.commit()
    db_session.refresh(folder)

    response = client.get("/api/v1/lore-folders/")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert any(f["id"] == folder.id for f in data)


def test_get_lore_folders_by_project(client, sample_project, db_session):
    """Test retrieving lore folders filtered by project."""
    from models import LoreFolder

    folder = LoreFolder(
        project_id=sample_project.id,
        name="Project Folder",
        position=0,
    )
    db_session.add(folder)
    db_session.commit()
    db_session.refresh(folder)

    response = client.get(f"/api/v1/lore-folders/?project_id={sample_project.id}")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert all(f["project_id"] == sample_project.id for f in data)
    assert any(f["id"] == folder.id for f in data)
