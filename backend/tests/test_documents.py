"""Tests for document management and the OpenAI embedding retry policy."""

from collections.abc import Iterator, Sequence
import os
from dataclasses import replace
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError, OpenAI

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://ragkb:test-password@localhost:5432/ragkb",
)

from app.api.routes import (
    get_document_repository,
    get_embedding_provider_factory,
)
from app.config import settings as application_settings
from app.db.documents import DocumentRecord
from app.ingestion.chunker import Chunk
from app.ingestion.embedder import OpenAIEmbeddingClient
from app.main import app


class MemoryDocumentRepository:
    """In-memory repository substitute for API behavior tests."""

    def __init__(self) -> None:
        self.documents: dict[UUID, dict[str, object]] = {}
        self.hashes: dict[str, UUID] = {}
        self.chunks: dict[UUID, list[Chunk]] = {}
        self.embedding_model_by_id: dict[UUID, str] = {}

    def _summary(self, document_id: UUID) -> DocumentRecord:
        document = self.documents[document_id]
        return cast(
            DocumentRecord,
            {
                **document,
                "chunk_count": len(self.chunks.get(document_id, [])),
            },
        )

    def find_by_hash(self, content_hash: str) -> DocumentRecord | None:
        document_id = self.hashes.get(content_hash)
        return self._summary(document_id) if document_id else None

    def create_processing(
        self,
        filename: str,
        file_type: str,
        content_hash: str,
    ) -> UUID | None:
        if content_hash in self.hashes:
            return None
        document_id = uuid4()
        self.hashes[content_hash] = document_id
        self.documents[document_id] = {
            "id": document_id,
            "filename": filename,
            "file_type": file_type,
            "status": "processing",
            "error_message": None,
            "page_count": None,
        }
        return document_id

    def save_chunks_and_mark_ready(
        self,
        document_id: UUID,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        embedding_model: str,
        page_count: int | None,
    ) -> None:
        assert len(chunks) == len(embeddings)
        self.chunks[document_id] = chunks
        self.embedding_model_by_id[document_id] = embedding_model
        self.documents[document_id].update(
            status="ready",
            error_message=None,
            page_count=page_count,
        )

    def mark_failed(self, document_id: UUID, error_message: str) -> None:
        self.documents[document_id].update(
            status="failed",
            error_message=error_message,
        )

    def list_documents(self) -> list[DocumentRecord]:
        return [self._summary(document_id) for document_id in self.documents]

    def delete(self, document_id: UUID) -> bool:
        if document_id not in self.documents:
            return False
        del self.documents[document_id]
        self.hashes = {
            content_hash: existing_id
            for content_hash, existing_id in self.hashes.items()
            if existing_id != document_id
        }
        self.chunks.pop(document_id, None)
        self.embedding_model_by_id.pop(document_id, None)
        return True


class FakeEmbeddingProvider:
    """Deterministic embedding provider for upload tests."""

    model = "text-embedding-3-small"
    dimensions = 1536

    def __init__(self, fail_with: Exception | None = None) -> None:
        self.inputs: list[str] = []
        self.call_count = 0
        self.fail_with = fail_with

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        self.call_count += 1
        self.inputs = list(texts)
        if self.fail_with is not None:
            raise self.fail_with
        return [[0.0] * 1536 for _ in texts]


@pytest.fixture
def api_dependencies() -> Iterator[
    tuple[TestClient, MemoryDocumentRepository, FakeEmbeddingProvider]
]:
    """Run the API with in-memory storage and a mocked embedding provider."""
    repository = MemoryDocumentRepository()
    provider = FakeEmbeddingProvider()
    app.dependency_overrides[get_document_repository] = lambda: repository
    app.dependency_overrides[get_embedding_provider_factory] = lambda: (
        lambda: provider
    )
    try:
        with patch("app.main.run_migrations"), TestClient(app) as client:
            yield client, repository, provider
    finally:
        app.dependency_overrides.clear()


def _upload(client: TestClient, filename: str, content: bytes):
    return client.post(
        "/documents",
        files={"file": (filename, content, "application/octet-stream")},
    )


def test_document_upload_embeds_and_lists_chunks(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
) -> None:
    """Successful uploads are embedded, stored as ready, and listed with counts."""
    client, repository, provider = api_dependencies
    content = (
        b"1. Warranty coverage\n\n"
        + b"The policy explains the product warranty period and claim process. " * 4
    )

    response = _upload(client, "warranty.txt", content)

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "ready"
    assert result["file_type"] == "txt"
    assert result["chunk_count"] == 1
    document_id = UUID(result["id"])
    assert repository.embedding_model_by_id[document_id] == provider.model
    assert provider.inputs[0].startswith("1. Warranty coverage\n\n")

    listing = client.get("/documents")

    assert listing.status_code == 200
    assert listing.json()[0]["filename"] == "warranty.txt"
    assert listing.json()[0]["chunk_count"] == 1


def test_duplicate_upload_returns_existing_document_without_embedding(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
) -> None:
    """Content hashes make repeated uploads idempotent."""
    client, repository, provider = api_dependencies
    content = b"1. Duplicate policy\n\n" + b"Relevant policy text. " * 10

    first = _upload(client, "first.txt", content)
    second = _upload(client, "renamed.txt", content)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["filename"] == "first.txt"
    assert len(repository.documents) == 1
    assert provider.call_count == 1


def test_failed_embedding_marks_document_failed_without_chunks(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
) -> None:
    """An embedding failure is surfaced and leaves no stored chunks."""
    client, repository, provider = api_dependencies
    provider.fail_with = RuntimeError("embedding service unavailable")
    content = b"1. Failure policy\n\n" + b"Enough source text for embedding. " * 6

    response = _upload(client, "failure.txt", content)

    assert response.status_code == 500
    assert "embedding service unavailable" in response.json()["detail"]
    document = next(iter(repository.documents.values()))
    document_id = cast(UUID, document["id"])
    assert document["status"] == "failed"
    assert "embedding service unavailable" in str(document["error_message"])
    assert repository.chunks.get(document_id, []) == []


def test_low_text_upload_is_failed_without_embedding(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
) -> None:
    """Documents below the extraction threshold are persisted as failed."""
    client, repository, provider = api_dependencies

    response = _upload(client, "empty.txt", b"Too short")

    assert response.status_code == 422
    assert "Little or no text extracted" in response.json()["detail"]
    document = next(iter(repository.documents.values()))
    assert document["status"] == "failed"
    assert "Little or no text extracted" in str(document["error_message"])
    assert provider.call_count == 0


def test_delete_document_removes_record_and_chunks(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
) -> None:
    """Deleting a document returns 204 and removes its associated chunks."""
    client, repository, _ = api_dependencies
    content = b"1. Deletion policy\n\n" + b"Enough text to create a chunk. " * 8
    created = _upload(client, "delete.txt", content)
    document_id = UUID(created.json()["id"])
    assert repository.chunks[document_id]

    response = client.delete(f"/documents/{document_id}")

    assert response.status_code == 204
    assert document_id not in repository.documents
    assert document_id not in repository.chunks


def test_oversized_upload_is_rejected(
    api_dependencies: tuple[
        TestClient, MemoryDocumentRepository, FakeEmbeddingProvider
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uploads above the configured byte limit return HTTP 413."""
    client, repository, provider = api_dependencies
    monkeypatch.setattr(
        "app.api.routes.settings",
        replace(application_settings, max_upload_size_mb=1),
    )

    response = _upload(
        client,
        "oversized.txt",
        b"over-limit content " * 70_000,
    )

    assert response.status_code == 413
    assert "exceeds the 1 MB" in response.json()["detail"]
    assert repository.documents == {}
    assert provider.call_count == 0


def test_embedding_retries_transient_openai_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The OpenAI client retries transient timeouts before returning embeddings."""
    delays: list[float] = []
    monkeypatch.setattr("tenacity.nap.time.sleep", delays.append)
    monkeypatch.setattr(
        "tenacity.wait.random.uniform", lambda _lower, upper: upper
    )
    client = Mock()
    client.embeddings.create.side_effect = [
        APITimeoutError(
            request=httpx.Request("POST", "https://api.openai.com/v1/embeddings")
        ),
        SimpleNamespace(
            data=[SimpleNamespace(index=0, embedding=[0.1] * 1536)]
        ),
        SimpleNamespace(
            data=[SimpleNamespace(index=0, embedding=[0.2] * 1536)]
        ),
    ]
    embedder = OpenAIEmbeddingClient(
        api_key="test-key",
        client=cast(OpenAI, client),
        batch_size=1,
    )

    embeddings = embedder.embed_texts(["test input", "second input"])

    assert len(embeddings) == 2
    assert all(len(vector) == 1536 for vector in embeddings)
    assert client.embeddings.create.call_count == 3
    assert all(
        len(call.kwargs["input"]) == 1
        for call in client.embeddings.create.call_args_list
    )
    assert delays == [1]
