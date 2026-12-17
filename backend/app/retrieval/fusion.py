"""Retrieval result fusion functions."""

from collections.abc import Sequence

from app.logging import log_stage_latency
from app.retrieval.vector import RetrievedChunk


@log_stage_latency
def reciprocal_rank_fusion(
    vector_results: Sequence[RetrievedChunk],
    keyword_results: Sequence[RetrievedChunk],
    *,
    rrf_k: int = 60,
    top_k: int,
) -> list[RetrievedChunk]:
    """Merge vector and PostgreSQL keyword ranks using reciprocal rank fusion."""
    scores: dict[str, float] = {}
    passages: dict[str, RetrievedChunk] = {}

    for rank, passage in enumerate(vector_results, 1):
        chunk_id = str(passage["id"])
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        passages.setdefault(chunk_id, passage)
    for rank, passage in enumerate(keyword_results, 1):
        chunk_id = str(passage["id"])
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
        passages.setdefault(chunk_id, passage)

    ranked = sorted(
        scores,
        key=lambda chunk_id: (-scores[chunk_id], str(passages[chunk_id]["id"])),
    )
    fused: list[RetrievedChunk] = []
    for chunk_id in ranked[:top_k]:
        passage = passages[chunk_id].copy()
        passage["similarity"] = scores[chunk_id]
        fused.append(passage)
    return fused
