"""Vector retrieval functions."""

from collections.abc import Sequence
from typing import Protocol, TypedDict
from uuid import UUID

from app.logging import log_stage_latency


class RetrievedChunk(TypedDict):
    """A source passage returned by cosine-similarity search."""

    id: UUID
    document: str
    page: int | None
    section: str | None
    content: str
    similarity: float


class ChunkSearchRepository(Protocol):
    """Database operations required by vector retrieval."""

    def search_chunks(
        self,
        embedding: Sequence[float],
        embedding_model: str,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Return the most similar ready chunks for one embedding model."""


@log_stage_latency
def search_chunks(
    repository: ChunkSearchRepository,
    embedding: Sequence[float],
    embedding_model: str,
    top_k: int,
) -> list[RetrievedChunk]:
    """Search ready chunks and log the retrieval stage latency."""
    return repository.search_chunks(embedding, embedding_model, top_k)
