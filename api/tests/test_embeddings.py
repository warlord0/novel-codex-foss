"""Semantic search is optional: with no Ollama configured nothing should be attempted."""

import asyncio
from unittest.mock import patch

from services import embeddings


def test_embedding_is_skipped_without_an_ollama_url():
    with (
        patch.object(embeddings, "OLLAMA_BASE_URL", ""),
        patch.object(embeddings.httpx, "AsyncClient") as client,
    ):
        vector = asyncio.run(embeddings._get_embedding("some text"))

    assert vector is None  # nosec
    client.assert_not_called()
