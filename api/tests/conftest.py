"""Pytest configuration and fixtures for API tests."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

# Add api directory to path
api_dir = Path(__file__).parent.parent
sys.path.insert(0, str(api_dir))

# Must be set before `database` is imported. Background helpers (FTS indexing,
# embeddings, app startup) open their own database.SessionLocal(), bypassing the
# fixtures below; without this they write to the real development database.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

import pytest  # trunk-ignore(ruff/E402)
from database import get_db
from fastapi.testclient import TestClient  # trunk-ignore(ruff/E402)
from main import app  # trunk-ignore(ruff/E402)
from models import Base  # trunk-ignore(ruff/E402)
from sqlalchemy import create_engine  # trunk-ignore(ruff/E402)
from sqlalchemy.orm import sessionmaker  # trunk-ignore(ruff/E402)

# Test database - use in-memory SQLite for speed
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="session")
def db_engine():
    """Create a test database engine for the session."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Create a new database session for a test."""
    connection = db_engine.connect()
    transaction = connection.begin()
    session_maker = sessionmaker(autocommit=False, autoflush=False, bind=connection)
    session = session_maker()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture(scope="session", autouse=True)
def _auth_tables():
    """Create the tables in the throwaway database the login middleware reads.

    That middleware opens database.SessionLocal itself rather than using the per-test
    session, so it needs real tables there.
    """
    import database  # trunk-ignore(ruff/E402)

    Base.metadata.create_all(bind=database.engine)


@pytest.fixture
def api_token(_auth_tables):
    """A fresh API token for the owner; it authenticates the `client` fixture.

    Made per test because some tests create or revoke tokens, which would
    invalidate one shared across the session.
    """
    import database  # trunk-ignore(ruff/E402)
    from services import auth  # trunk-ignore(ruff/E402)

    with database.SessionLocal() as db:
        auth.ensure_owner(db)
        owner = auth.get_owner(db)
        assert owner is not None  # nosec
        return auth.create_api_token(db, owner)


@pytest.fixture(scope="function")
def client(db_session, monkeypatch, api_token):
    """Create a test client with test database dependency override.

    GraphQL doesn't go through FastAPI's Depends(get_db) at all --
    DBSessionExtension (api/graphql_app/resolvers.py) opens its own
    SessionLocal() directly per request, bypassing app.dependency_overrides
    entirely. Discovered writing the first GraphQL test (Phase 6, see
    archive/graphql-poc-proposal.md): without this patch, GraphQL
    queries in tests silently hit the real dev database instead of the
    isolated in-memory one, returning real project/book data instead of
    each test's fixtures. Patched here so GraphQL requests share the same
    per-test db_session/transaction REST requests already get.
    """
    import graphql_app.resolvers as gql_resolvers  # trunk-ignore(ruff/E402)

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    def _test_request_started(_self, context):
        context["db"] = db_session

    def _test_request_finished(_self, _context):
        # db_session's own fixture teardown (rollback + close) handles
        # cleanup; closing it here would break any later GraphQL/REST call
        # within the same test.
        pass

    monkeypatch.setattr(gql_resolvers.DBSessionExtension, "request_started", _test_request_started)
    monkeypatch.setattr(
        gql_resolvers.DBSessionExtension, "request_finished", _test_request_finished
    )

    with TestClient(app, headers={"Authorization": f"Bearer {api_token}"}) as test_client:
        yield test_client

    # Clean up
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def disable_embeddings(monkeypatch):
    """Replace all background embedding tasks with no-ops for every test.

    Background embed functions open their own SessionLocal() pointing to the
    development database, which would contaminate it with test data and cause
    UNIQUE constraint collisions across tests.  Mocking them out here keeps
    tests fully isolated from both Ollama and the dev database.

    We patch both the canonical module attribute AND the name already bound in
    each route module.  Route files use ``from services.embeddings import …``
    which captures a direct reference to the function object at import time;
    patching only services.embeddings.* does not update those local bindings.

    routes.lore_documents, routes.characters, and routes.chapters only
    bind embed_* now -- their delete endpoints (which used
    delete_lore_document_embedding / delete_character_embedding /
    delete_chapter_embedding) were retired to GraphQL
    (archive/graphql-poc-proposal.md), so those names aren't
    imported there anymore. GraphQL's mutation resolvers
    (api/graphql_app/resolvers.py) bind embed_lore_document/
    delete_lore_document_embedding, embed_character/
    delete_character_embedding (Phase 7 bite 2), and embed_chapter/
    delete_chapter_embedding (Phase 9 bite 2) themselves for the same
    operations, so they need the same isolation as their REST-route
    counterparts -- this fixture's job is "disable it everywhere," not
    "disable it everywhere a test happens to reach today."
    """
    import graphql_app.resolvers as gql_resolvers  # trunk-ignore(ruff/E402)
    import routes.chapters as ch  # trunk-ignore(ruff/E402)
    import routes.characters as chars  # trunk-ignore(ruff/E402)
    import routes.lore_documents as lore  # trunk-ignore(ruff/E402)
    import services.embeddings as emb  # trunk-ignore(ruff/E402)

    noop = AsyncMock(return_value=None)

    # Patch canonical module (for any code that looks up via the module)
    monkeypatch.setattr(emb, "embed_chapter", noop)
    monkeypatch.setattr(emb, "embed_lore_document", noop)
    monkeypatch.setattr(emb, "embed_character", noop)
    monkeypatch.setattr(emb, "delete_chapter_embedding", noop)
    monkeypatch.setattr(emb, "delete_lore_document_embedding", noop)
    monkeypatch.setattr(emb, "delete_character_embedding", noop)

    # Patch the local bindings captured by each route/resolver module at import time
    monkeypatch.setattr(ch, "embed_chapter", noop)
    monkeypatch.setattr(lore, "embed_lore_document", noop)
    monkeypatch.setattr(chars, "embed_character", noop)
    monkeypatch.setattr(gql_resolvers, "embed_lore_document", noop)
    monkeypatch.setattr(gql_resolvers, "delete_lore_document_embedding", noop)
    monkeypatch.setattr(gql_resolvers, "embed_character", noop)
    monkeypatch.setattr(gql_resolvers, "delete_character_embedding", noop)
    monkeypatch.setattr(gql_resolvers, "embed_chapter", noop)
    monkeypatch.setattr(gql_resolvers, "delete_chapter_embedding", noop)


@pytest.fixture
def sample_project(db_session):
    """Create a sample project for testing."""
    from models import Project

    project = Project(title="Test Project", description="A test project")
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


@pytest.fixture
def sample_book(db_session, sample_project):
    """Create a sample book for testing."""
    from models import Book

    book = Book(
        title="Test Book",
        project_id=sample_project.id,
        word_count=0,
    )
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)
    return book


@pytest.fixture
def sample_chapter(db_session, sample_book):
    """Create a sample chapter for testing."""
    from models import Chapter

    chapter = Chapter(
        book_id=sample_book.id,
        sequence=1,
        title="Test Chapter",
        content="This is a test chapter with some content.",
        word_count=8,
    )
    db_session.add(chapter)
    db_session.commit()
    db_session.refresh(chapter)
    return chapter


@pytest.fixture
def sample_character(db_session, sample_project):
    """Create a sample character for testing."""
    from models import Character

    character = Character(
        project_id=sample_project.id,
        name="John Smith",
        aliases="Johnny, J.S.",
        description="A test character",
    )
    db_session.add(character)
    db_session.commit()
    db_session.refresh(character)
    return character
