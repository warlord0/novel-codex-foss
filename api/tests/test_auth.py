"""Single-owner login: sessions, API tokens, password changes and throttling."""

import pytest
from database import SessionLocal
from fastapi.testclient import TestClient
from main import app
from routes import auth as auth_routes
from services import auth

PASSWORD = "a long test passphrase"


@pytest.fixture
def owner_password(api_token):
    """Give the owner a known password (this also ends any earlier sessions)."""
    with SessionLocal() as db:
        owner = auth.get_owner(db)
        assert owner is not None  # nosec
        auth.set_password(db, owner, PASSWORD)
    return PASSWORD


@pytest.fixture(autouse=True)
def fresh_limiter(monkeypatch):
    monkeypatch.setattr(auth_routes, "limiter", auth.LoginLimiter())


@pytest.fixture
def anonymous():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def logged_in(anonymous, owner_password):
    response = anonymous.post("/api/v1/auth/login", json={"password": owner_password})
    assert response.status_code == 200  # nosec
    return anonymous


@pytest.mark.parametrize("path", ["/api/v1/series/", "/graphql/", "/uploads/x.png", "/docs"])
def test_data_and_docs_need_a_login(anonymous, path):
    assert anonymous.get(path).status_code == 401  # nosec


def test_frontend_files_stay_public_so_the_login_page_can_load(anonymous):
    assert anonymous.get("/").status_code != 401  # nosec


def test_status_is_public_and_says_who_you_are(anonymous, api_token):
    assert anonymous.get("/api/v1/auth/status").json() == {  # nosec
        "authenticated": False,
        "method": None,
    }
    with_token = anonymous.get(
        "/api/v1/auth/status", headers={"Authorization": f"Bearer {api_token}"}
    )
    assert with_token.json() == {"authenticated": True, "method": "token"}  # nosec


def test_login_opens_the_api_and_logout_closes_it(logged_in):
    assert logged_in.get("/api/v1/auth/status").json()["method"] == "session"  # nosec
    assert logged_in.post("/graphql/", json={"query": "{ projects { id } }"}).status_code == 200  # nosec

    logged_in.post("/api/v1/auth/logout")

    assert logged_in.get("/api/v1/auth/status").json()["authenticated"] is False  # nosec


def test_wrong_password_is_refused_and_sets_no_cookie(anonymous, owner_password):
    response = anonymous.post("/api/v1/auth/login", json={"password": "nope"})

    assert response.status_code == 401  # nosec
    assert "set-cookie" not in response.headers  # nosec


def test_repeated_failures_are_throttled(anonymous, owner_password):
    for _ in range(5):
        anonymous.post("/api/v1/auth/login", json={"password": "nope"})

    response = anonymous.post("/api/v1/auth/login", json={"password": owner_password})

    assert response.status_code == 429  # nosec
    assert int(response.headers["retry-after"]) > 0  # nosec


def test_changing_the_password_ends_other_sessions(logged_in):
    other = TestClient(app)
    other.cookies.set(auth.SESSION_COOKIE, logged_in.cookies[auth.SESSION_COOKIE])
    assert other.get("/api/v1/auth/status").json()["authenticated"] is True  # nosec

    response = logged_in.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "another long passphrase"},
    )

    assert response.status_code == 204  # nosec
    assert other.get("/api/v1/auth/status").json()["authenticated"] is False  # nosec
    assert logged_in.get("/api/v1/auth/status").json()["authenticated"] is True  # nosec
    fresh = TestClient(app)
    assert fresh.post("/api/v1/auth/login", json={"password": PASSWORD}).status_code == 401  # nosec
    new = {"password": "another long passphrase"}
    assert fresh.post("/api/v1/auth/login", json=new).status_code == 200  # nosec


def test_password_change_checks_the_current_password_and_length(logged_in):
    wrong = logged_in.post(
        "/api/v1/auth/password",
        json={"current_password": "wrong", "new_password": "another long passphrase"},
    )
    short = logged_in.post(
        "/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "short"}
    )

    assert (wrong.status_code, short.status_code) == (403, 422)  # nosec


def test_an_api_token_cannot_manage_credentials(anonymous, api_token):
    headers = {"Authorization": f"Bearer {api_token}"}

    password = anonymous.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "another long passphrase"},
        headers=headers,
    )
    token = anonymous.post("/api/v1/auth/api-token", headers=headers)

    assert (password.status_code, token.status_code) == (401, 401)  # nosec


def test_a_new_api_token_replaces_the_old_one_and_can_be_revoked(logged_in):
    first = logged_in.post("/api/v1/auth/api-token").json()["token"]
    second = logged_in.post("/api/v1/auth/api-token").json()["token"]
    probe = TestClient(app)

    def status(token):
        return probe.post(
            "/graphql/",
            json={"query": "{ projects { id } }"},
            headers={"Authorization": f"Bearer {token}"},
        ).status_code

    assert (status(first), status(second)) == (401, 200)  # nosec
    assert logged_in.get("/api/v1/auth/api-token").json() == {"exists": True}  # nosec

    logged_in.delete("/api/v1/auth/api-token")

    assert status(second) == 401  # nosec
    assert logged_in.get("/api/v1/auth/api-token").json() == {"exists": False}  # nosec


def test_first_start_generates_a_password_once(db_session, monkeypatch):
    monkeypatch.delenv("NOVEL_CODEX_PASSWORD", raising=False)

    generated = auth.ensure_owner(db_session)

    assert generated and len(generated) >= auth.MIN_PASSWORD_LENGTH  # nosec
    owner = auth.get_owner(db_session)
    assert owner is not None and auth.verify_password(generated, owner.password_hash)  # nosec
    assert generated not in owner.password_hash  # nosec
    assert auth.ensure_owner(db_session) is None  # nosec


def test_first_start_uses_a_chosen_password_without_echoing_it(db_session, monkeypatch):
    monkeypatch.setenv("NOVEL_CODEX_PASSWORD", "chosen by the owner")

    assert auth.ensure_owner(db_session) is None  # nosec
    owner = auth.get_owner(db_session)
    assert owner is not None and auth.verify_password("chosen by the owner", owner.password_hash)  # nosec


def test_an_empty_password_setting_means_generate_one(db_session, monkeypatch):
    # docker compose sets NOVEL_CODEX_PASSWORD to "" when .env does not define it
    monkeypatch.setenv("NOVEL_CODEX_PASSWORD", "")

    assert auth.ensure_owner(db_session)  # nosec


def test_a_too_short_chosen_password_stops_startup(db_session, monkeypatch):
    monkeypatch.setenv("NOVEL_CODEX_PASSWORD", "short")

    with pytest.raises(RuntimeError, match="at least"):
        auth.ensure_owner(db_session)


def test_expired_and_tampered_sessions_are_rejected(db_session, monkeypatch):
    monkeypatch.delenv("NOVEL_CODEX_PASSWORD", raising=False)
    auth.ensure_owner(db_session)
    owner = auth.get_owner(db_session)
    assert owner is not None  # nosec
    cookie = auth.make_session(owner)

    expiry, _, signature = cookie.partition(".")
    assert auth.session_is_valid(owner, cookie)  # nosec
    assert not auth.session_is_valid(owner, f"{int(expiry) + 1}.{signature}")  # nosec
    monkeypatch.setattr(auth.time, "time", lambda: int(expiry) + 1)
    assert not auth.session_is_valid(owner, cookie)  # nosec


def test_graphql_without_trailing_slash_redirects_keeping_the_method(client):
    # In the production image the static frontend mount sits at "/", so without
    # an explicit route "/graphql" fell through to it and POST got a 405.
    response = client.post("/graphql", json={"query": "{__typename}"}, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/graphql/"
