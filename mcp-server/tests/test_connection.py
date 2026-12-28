"""How the server finds and authenticates to the Novel Codex API."""

import asyncio
import importlib
from functools import partial

import httpx
import pytest
from novel_codex_mcp import utils


def _record_requests(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"data": {}})

    monkeypatch.setattr(
        utils.httpx,
        "AsyncClient",
        partial(httpx.AsyncClient, transport=httpx.MockTransport(handler)),
    )
    return seen


def test_token_is_sent_to_both_the_rest_and_graphql_endpoints(monkeypatch):
    monkeypatch.setenv("NOVEL_CODEX_API_TOKEN", "s3cret")
    seen = _record_requests(monkeypatch)

    asyncio.run(utils.api_call("/projects/"))
    asyncio.run(utils.graphql_call("{ projects { id } }"))

    assert [r.headers["authorization"] for r in seen] == ["Bearer s3cret"] * 2  # nosec


def test_no_authorization_header_without_a_token(monkeypatch):
    monkeypatch.delenv("NOVEL_CODEX_API_TOKEN", raising=False)
    seen = _record_requests(monkeypatch)

    asyncio.run(utils.api_call("/projects/"))

    assert "authorization" not in seen[0].headers  # nosec


def test_a_refused_login_tells_the_user_how_to_get_a_token(monkeypatch):
    refuse = httpx.MockTransport(
        lambda _: httpx.Response(401, json={"detail": "Not authenticated"})
    )
    monkeypatch.setattr(utils.httpx, "AsyncClient", partial(httpx.AsyncClient, transport=refuse))

    rest = asyncio.run(utils.api_call("/series/"))
    graphql = asyncio.run(utils.graphql_call("{ projects { id } }"))

    for result in (rest, graphql):
        assert "NOVEL_CODEX_API_TOKEN" in result["error"]  # nosec


@pytest.fixture
def reloaded_utils(monkeypatch):
    yield lambda: importlib.reload(utils)
    monkeypatch.undo()
    importlib.reload(utils)


def test_api_url_sets_both_endpoints_and_ignores_a_trailing_slash(monkeypatch, reloaded_utils):
    monkeypatch.setenv("NOVEL_CODEX_URL", "http://codex.example:9000/")

    module = reloaded_utils()

    assert module.API_BASE == "http://codex.example:9000/api/v1"  # nosec
    assert module.GRAPHQL_URL == "http://codex.example:9000/graphql/"  # nosec
