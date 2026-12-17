"""Mocked HTTP tests for Ollama clients and vector-dimension migrations."""

import json
import os
from typing import cast

import httpx
import pytest

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://ragkb:test-password@localhost:5432/ragkb",
)

from app.config import load_settings
from app.db.migration_0002_embedding_dimensions import (
    check_embedding_dimension,
    embedding_configuration_needs_migration,
)
from app.generation.llm import (
    ChatMessage,
    OllamaChatClient,
    create_llm_provider,
)
from app.ingestion.embedder import (
    EmbeddingProvider,
    OllamaEmbeddingClient,
    create_embedding_provider,
    embed_documents,
    embed_query,
)


class RecordingEmbeddingProvider:
    """Capture input strings passed through the shared provider interface."""

    def __init__(self) -> None:
        self.model = "nomic-embed-text"
        self.dimensions = 4
        self.inputs: list[str] = []

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.inputs.extend(texts)
        return [[0.0] * self.dimensions for _ in texts]


class MigrationCursor:
    """Provide a fixed PostgreSQL formatted type for migration validation."""

    def __init__(
        self,
        column_type: str | None,
        *,
        mismatch_exists: bool = False,
    ) -> None:
        self.column_type = column_type
        self.mismatch_exists = mismatch_exists
        self.executed_query = ""
        self.results: list[tuple[Any, ...] | None] = []
        self._fetch_index = 0

    def execute(self, query: str, parameters: object = None) -> None:
        self.executed_query = query
        if "format_type" in query:
            self.results = [
                (self.column_type,) if self.column_type is not None else None
            ]
        elif "SELECT EXISTS" in query:
            self.results = [(self.mismatch_exists,)]

    def fetchone(self) -> tuple[str] | None:
        if not self.results:
            return (self.column_type,) if self.column_type is not None else None
        result = self.results[0]
        self.results = []
        return result


def _client(handler: httpx.MockTransport) -> httpx.Client:
    """Create an HTTP client whose requests never leave the test process."""
    return httpx.Client(transport=handler, timeout=1)


def test_ollama_embedding_batches_inputs() -> None:
    """Ollama receives batches and preserves the embedding order."""
    requests: list[dict[str, object]] = []
    endpoints: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        endpoints.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "embeddings": [
                    [float(index)] * 4 for index, _ in enumerate(payload["input"])
                ]
            },
        )

    client = _client(httpx.MockTransport(handler))
    embedder = OllamaEmbeddingClient(
        base_url="http://ollama.test/",
        model="nomic-embed-text",
        dimensions=4,
        batch_size=2,
        client=client,
    )

    vectors = embedder.embed_texts(["first", "second", "third"])

    assert len(requests) == 2
    assert endpoints == [
        "http://ollama.test/api/embed",
        "http://ollama.test/api/embed",
    ]
    assert requests[0] == {
        "model": "nomic-embed-text",
        "input": ["first", "second"],
    }
    assert requests[1]["input"] == ["third"]
    assert len(vectors) == 3
    assert all(len(vector) == 4 for vector in vectors)
    assert vectors[0][0] == vectors[2][0] == 0.0
    client.close()


def test_ollama_embedding_rejects_wrong_dimensions() -> None:
    """A vector with the wrong configured dimension fails clearly."""
    client = _client(
        httpx.MockTransport(
            lambda _: httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]})
        )
    )
    embedder = OllamaEmbeddingClient(
        base_url="http://ollama.test",
        model="test-model",
        dimensions=4,
        client=client,
    )

    with pytest.raises(
        ValueError,
        match=r"Embedding vector 0 has 3 dimensions; EMBEDDING_DIMENSIONS is 4",
    ):
        embedder.embed_texts(["input"])
    client.close()


def test_ollama_embedding_retries_transient_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A transient server error is retried using the configured policy."""
    delays: list[float] = []
    monkeypatch.setattr("tenacity.nap.time.sleep", delays.append)
    monkeypatch.setattr(
        "tenacity.wait.random.uniform", lambda *bounds: max(bounds)
    )
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": "temporarily unavailable"})
        return httpx.Response(200, json={"embeddings": [[0.1] * 4]})

    client = _client(httpx.MockTransport(handler))
    embedder = OllamaEmbeddingClient(
        base_url="http://ollama.test",
        model="test-model",
        dimensions=4,
        client=client,
    )

    assert len(embedder.embed_texts(["input"])) == 1
    assert attempts == 2
    assert delays == [1]
    client.close()


def test_nomic_embedding_uses_distinct_document_and_query_prefixes() -> None:
    """Document and query embeddings apply Nomic's asymmetric prefixes."""
    provider = RecordingEmbeddingProvider()

    embed_documents(provider, ["source passage"])
    embed_query(cast(EmbeddingProvider, provider), "search phrase")

    assert provider.inputs == [
        "search_document: source passage",
        "search_query: search phrase",
    ]


def test_ollama_provider_does_not_require_openai_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ollama provider configuration works with an empty OpenAI key."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://ragkb:test-password@localhost:5432/ragkb",
    )
    monkeypatch.setenv("EMBEDDING_PROVIDER", "ollama")
    monkeypatch.setenv("EMBEDDING_MODEL", "nomic-embed-text")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test")

    settings = load_settings()
    provider = create_embedding_provider(settings)

    assert isinstance(provider, OllamaEmbeddingClient)
    assert provider.model == "nomic-embed-text"
    assert provider.dimensions == 768
    provider.close()


def test_ollama_chat_provider_uses_configured_llm_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The chat provider factory reads the configured model and Ollama URL."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://ragkb:test-password@localhost:5432/ragkb",
    )
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:3b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434")

    provider = create_llm_provider(load_settings())

    assert isinstance(provider, OllamaChatClient)
    assert provider.model == "qwen2.5:3b"
    provider.close()


def test_migration_dimension_check_rejects_mismatched_column() -> None:
    """Startup validation explains when pgvector and configuration diverge."""
    cursor = MigrationCursor("vector(1536)")

    with pytest.raises(
        RuntimeError,
        match=r"chunks.embedding is vector\(1536\).*EMBEDDING_DIMENSIONS=768",
    ):
        check_embedding_dimension(cursor, 768)


def test_migration_dimension_check_accepts_matching_column() -> None:
    """Startup validation accepts the configured pgvector dimension."""
    cursor = MigrationCursor("vector(768)")

    check_embedding_dimension(cursor, 768)

    assert "chunks" in cursor.executed_query


def test_migration_detects_dimension_change_after_schema_migration() -> None:
    """A changed embedding dimension triggers reapplication at startup."""
    cursor = MigrationCursor("vector(1536)")

    needs_migration = embedding_configuration_needs_migration(
        cursor,
        768,
        "nomic-embed-text",
    )

    assert needs_migration is True


def test_migration_detects_embedding_model_change_with_same_dimension() -> None:
    """A changed embedding model invalidates existing vectors even at equal size."""
    cursor = MigrationCursor("vector(768)", mismatch_exists=True)

    needs_migration = embedding_configuration_needs_migration(
        cursor,
        768,
        "nomic-embed-text",
    )

    assert needs_migration is True


def test_ollama_chat_uses_configured_model_and_deterministic_options() -> None:
    """The chat client posts a non-streaming, zero-temperature request."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "message": {"content": "Grounded reply"},
                "prompt_eval_count": 24,
                "eval_count": 8,
            },
        )

    client = _client(httpx.MockTransport(handler))
    chat = OllamaChatClient(
        base_url="http://ollama.test/",
        model="llama3.2",
        client=client,
    )
    messages: list[ChatMessage] = [
        {"role": "user", "content": "Hello"},
    ]

    result = chat.chat_with_usage(messages)

    assert result.content == "Grounded reply"
    assert result.prompt_tokens == 24
    assert result.completion_tokens == 8
    assert captured["url"] == "http://ollama.test/api/chat"
    assert captured["json"] == {
        "model": "llama3.2",
        "messages": [{"role": "user", "content": "Hello"}],
        "options": {"temperature": 0},
        "stream": False,
    }
    client.close()


def test_ollama_chat_retries_transient_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Ollama chat client retries temporary server failures."""
    delays: list[float] = []
    monkeypatch.setattr("tenacity.nap.time.sleep", delays.append)
    monkeypatch.setattr(
        "tenacity.wait.random.uniform", lambda *bounds: max(bounds)
    )
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"error": "temporarily unavailable"})
        return httpx.Response(200, json={"message": {"content": "Ready"}})

    client = _client(httpx.MockTransport(handler))
    chat = OllamaChatClient(
        base_url="http://ollama.test",
        model="llama3.2",
        client=client,
    )

    assert chat.chat([{"role": "user", "content": "Hello"}]) == "Ready"
    assert attempts == 2
    assert delays == [1]
    client.close()


def test_ollama_chat_retries_exhaust_with_increasing_delays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exhausted chat retries preserve the final error and exponential waits."""
    delays: list[float] = []
    monkeypatch.setattr("tenacity.nap.time.sleep", delays.append)
    monkeypatch.setattr(
        "tenacity.wait.random.uniform", lambda *bounds: max(bounds)
    )
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503, json={"error": "temporarily unavailable"})

    client = _client(httpx.MockTransport(handler))
    chat = OllamaChatClient(
        base_url="http://ollama.test",
        model="llama3.2",
        client=client,
    )

    with pytest.raises(httpx.HTTPStatusError) as error:
        chat.chat([{"role": "user", "content": "Hello"}])

    assert error.value.response.status_code == 503
    assert attempts == 5
    assert delays == [1, 2, 4, 8]
    assert all(earlier < later for earlier, later in zip(delays, delays[1:]))
    client.close()
