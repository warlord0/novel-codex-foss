"""Tests for lore document REST endpoints.

Only the bulk-import and spelling-utility endpoints survive here --
create/get/update/archive/unarchive/delete were retired once the
frontend and MCP fully migrated Lore to GraphQL
(archive/graphql-poc-proposal.md). Fixture setup below creates
documents directly via the ORM rather than through the (now-removed)
create endpoint.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import database
from models import Base, LoreDocument
from scripts import reindex_embeddings
from sqlalchemy import text


def test_check_lore_document_spelling_retrospective(client, sample_project, db_session):
    """spelling-check counts American spellings on an existing document without content."""
    doc = LoreDocument(
        project_id=sample_project.id,
        title="Notes",
        content="The color and armor were analyzed.",
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    response = client.get(f"/api/v1/lore-documents/{doc.id}/spelling-check")

    assert response.status_code == 200
    data = response.json()
    assert data == {"document_id": doc.id, "american_spellings_count": 3}


def test_check_lore_document_spelling_not_found(client):
    response = client.get("/api/v1/lore-documents/999999/spelling-check")
    assert response.status_code == 404


def test_convert_lore_document_spelling(client, sample_project, db_session):
    """convert-spelling replaces American spellings and the count drops to zero."""
    doc = LoreDocument(
        project_id=sample_project.id,
        title="Notes",
        content="The color and armor were analyzed.",
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    response = client.post(f"/api/v1/lore-documents/{doc.id}/convert-spelling")

    assert response.status_code == 200
    data = response.json()
    assert data["content"] == "The colour and armour were analysed."
    assert data["american_spellings_count"] == 0

    # The store_lore_history trigger (raw SQL via Alembic) snapshots the
    # pre-conversion content, but the test DB is built from Base.metadata
    # rather than the migrations, so it isn't present here — see test_history.py.


def test_create_lore_documents_batch(client, sample_project, db_session):
    """Test creating multiple lore documents in one call."""
    payload = [
        {"project_id": sample_project.id, "title": "Doc A", "content": "Content A"},
        {"project_id": sample_project.id, "title": "Doc B", "content": "Content B"},
    ]
    response = client.post("/api/v1/lore-documents/batch", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert {d["title"] for d in data} == {"Doc A", "Doc B"}
    assert all(d["project_id"] == sample_project.id for d in data)
    assert all("id" in d for d in data)

    titles = {
        title
        for (title,) in db_session.query(LoreDocument.title)
        .filter(LoreDocument.project_id == sample_project.id)
        .all()
    }
    assert {"Doc A", "Doc B"}.issubset(titles)


def test_create_lore_documents_batch_empty_list(client):
    """An empty batch is a no-op, not an error."""
    response = client.post("/api/v1/lore-documents/batch", json=[])

    assert response.status_code == 200
    assert response.json() == []


def _archived_doc(db_session, project_id):
    doc = LoreDocument(
        project_id=project_id, title="Old", content="The color red.", is_archived=True
    )
    db_session.add(doc)
    db_session.commit()
    return doc


def test_editing_an_archived_document_keeps_it_out_of_search(
    client, sample_project, db_session, monkeypatch
):
    import graphql_app.resolvers as gql_resolvers

    index, embed = MagicMock(), MagicMock()
    monkeypatch.setattr(gql_resolvers, "index_lore_document_fts", index)
    monkeypatch.setattr(gql_resolvers, "embed_lore_document", embed)
    doc = _archived_doc(db_session, sample_project.id)

    response = client.post(
        "/graphql",
        json={
            "query": "mutation($id: ID!) "
            '{ updateLoreDocument(id: $id, input: {content: "New"}) { content } }',
            "variables": {"id": doc.id},
        },
    )

    assert response.json()["data"]["updateLoreDocument"]["content"] == "New"
    index.assert_not_called()
    embed.assert_not_called()


def test_converting_spelling_of_an_archived_document_keeps_it_out_of_search(
    client, sample_project, db_session, monkeypatch
):
    import routes.lore_documents as lore_routes

    index, embed = MagicMock(), MagicMock()
    monkeypatch.setattr(lore_routes, "index_lore_document_fts", index)
    monkeypatch.setattr(lore_routes, "embed_lore_document", embed)
    doc = _archived_doc(db_session, sample_project.id)

    response = client.post(f"/api/v1/lore-documents/{doc.id}/convert-spelling")

    assert response.json()["content"] == "The colour red."
    index.assert_not_called()
    embed.assert_not_called()


def test_reindex_skips_archived_documents(monkeypatch):
    """Runs against the throwaway DATABASE_URL set in conftest."""
    # The script opens its own sessions, so the db_session fixture can't be used.
    database.create_fts_tables()
    Base.metadata.create_all(bind=database.engine)
    with database.SessionLocal() as db:
        live = LoreDocument(project_id=1, title="Live", content="kept")
        archived = LoreDocument(project_id=1, title="Old", content="dropped", is_archived=True)
        db.add_all([live, archived])
        db.commit()
        live_id, archived_id = live.id, archived.id
    embedded = AsyncMock(return_value=(0, 0, 0))
    monkeypatch.setattr(reindex_embeddings, "_reindex", embedded)

    reindex_embeddings.reindex_lore_fts()
    asyncio.run(reindex_embeddings.reindex_lore())

    with database.SessionLocal() as db:
        indexed = set(db.scalars(text("SELECT document_id FROM fts_lore_documents")))
        db.query(LoreDocument).filter(LoreDocument.id.in_([live_id, archived_id])).delete()
        db.execute(text("DELETE FROM fts_lore_documents"))
        db.commit()
    embed_ids = {row[0] for row in embedded.call_args.args[2]}
    assert live_id in indexed and live_id in embed_ids
    assert archived_id not in indexed and archived_id not in embed_ids


def test_deleting_a_lore_folder_clears_search_entries_for_nested_documents(
    client, sample_project, db_session, monkeypatch
):
    """The folder delete cascades to documents; their FTS and embeddings must go too."""
    from graphql_app import resolvers
    from models import LoreFolder

    folder = LoreFolder(project_id=sample_project.id, name="Outer")
    db_session.add(folder)
    db_session.flush()
    sub = LoreFolder(project_id=sample_project.id, name="Inner", parent_folder_id=folder.id)
    db_session.add(sub)
    db_session.flush()
    docs = [
        LoreDocument(project_id=sample_project.id, folder_id=f.id, title=t, content="x")
        for f, t in ((folder, "Top"), (sub, "Nested"))
    ]
    db_session.add_all(docs)
    db_session.commit()
    ids = {d.id for d in docs}

    fts, embedding = MagicMock(), AsyncMock()
    monkeypatch.setattr(resolvers, "delete_lore_document_fts", fts)
    monkeypatch.setattr(resolvers, "delete_lore_document_embedding", embedding)

    response = client.post(
        "/graphql/",
        json={
            "query": "mutation($id: ID!) { deleteLoreFolder(id: $id) }",
            "variables": {"id": folder.id},
        },
    )

    assert response.json()["data"]["deleteLoreFolder"] is True
    assert {call.args[0] for call in fts.call_args_list} == ids
    assert {call.args[0] for call in embedding.call_args_list} == ids


def test_reindex_removes_embeddings_of_entities_no_longer_indexed(db_session):
    """Plain tables stand in for the chunk and vec tables; the cleanup is table-agnostic SQL."""
    db_session.execute(text("CREATE TABLE t_chunks (id INTEGER PRIMARY KEY, doc_id INTEGER)"))
    db_session.execute(text("CREATE TABLE t_vec (chunk_id INTEGER)"))
    for chunk_id, doc_id in ((1, 10), (2, 10), (3, 11)):
        db_session.execute(
            text("INSERT INTO t_chunks VALUES (:c, :d)"), {"c": chunk_id, "d": doc_id}
        )
        db_session.execute(text("INSERT INTO t_vec VALUES (:c)"), {"c": chunk_id})
    db_session.commit()

    reindex_embeddings._remove_orphans(db_session, "t", {10}, "t_chunks", "t_vec", "doc_id")

    assert set(db_session.scalars(text("SELECT doc_id FROM t_chunks"))) == {10}  # nosec
    assert set(db_session.scalars(text("SELECT chunk_id FROM t_vec"))) == {1, 2}  # nosec
