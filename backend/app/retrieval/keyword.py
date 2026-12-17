"""PostgreSQL full-text retrieval functions."""

from typing import Protocol

from app.logging import log_stage_latency
from app.retrieval.vector import RetrievedChunk


class ChunkKeywordSearchRepository(Protocol):
    """Database operations required by PostgreSQL keyword retrieval."""

    def search_chunks_keyword(
        self,
        question: str,
        embedding_model: str,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Return the top full-text matches from ready documents."""


@log_stage_latency
def search_chunks_keyword(
    repository: ChunkKeywordSearchRepository,
    question: str,
    embedding_model: str,
    top_k: int,
) -> list[RetrievedChunk]:
    """Search ready chunks with PostgreSQL full-text search."""
    return repository.search_chunks_keyword(question, embedding_model, top_k)
