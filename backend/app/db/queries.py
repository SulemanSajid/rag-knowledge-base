"""PostgreSQL operations for vector retrieval and query history."""

from collections.abc import Sequence
from uuid import UUID

import psycopg
from pgvector import Vector
from psycopg.rows import dict_row
from pgvector.psycopg import register_vector

from app.retrieval.vector import RetrievedChunk

_VECTOR_SEARCH_QUERY = """
    SELECT c.id, d.filename AS document, c.page_number AS page,
           c.section_title AS section, c.content,
           1 - (c.embedding <=> %s) AS similarity
    FROM chunks AS c
    JOIN documents AS d ON d.id = c.document_id
    WHERE d.status = 'ready'
      AND c.embedding_model = %s
      AND c.embedding IS NOT NULL
    ORDER BY c.embedding <=> %s ASC, c.id
    LIMIT %s
"""

_KEYWORD_SEARCH_QUERY = """
    SELECT c.id, d.filename AS document, c.page_number AS page,
           c.section_title AS section, c.content,
           ts_rank_cd(c.tsv, plainto_tsquery('english', %s)) AS similarity
    FROM chunks AS c
    JOIN documents AS d ON d.id = c.document_id
    WHERE d.status = 'ready'
      AND c.embedding_model = %s
      AND c.embedding IS NOT NULL
      AND c.tsv @@ plainto_tsquery('english', %s)
    ORDER BY similarity DESC, c.id
    LIMIT %s
"""


class QueryRepository:
    """Run vector searches and persist query telemetry."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def search_chunks(
        self,
        embedding: Sequence[float],
        embedding_model: str,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Return nearest chunks from ready documents using cosine distance."""
        vector = Vector(list(embedding))
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            register_vector(connection)
            rows = connection.execute(
                _VECTOR_SEARCH_QUERY,
                (vector, embedding_model, vector, top_k),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "document": row["document"],
                "page": row["page"],
                "section": row["section"],
                "content": row["content"],
                "similarity": float(row["similarity"]),
            }
            for row in rows
        ]

    def search_chunks_keyword(
        self,
        question: str,
        embedding_model: str,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Return nearest chunks from ready documents using PostgreSQL FTS."""
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            rows = connection.execute(
                _KEYWORD_SEARCH_QUERY,
                (question, embedding_model, question, top_k),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "document": row["document"],
                "page": row["page"],
                "section": row["section"],
                "content": row["content"],
                "similarity": float(row["similarity"]),
            }
            for row in rows
        ]

    def get_metrics(self) -> dict[str, int]:
        """Return basic document and query counters for operational monitoring."""
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            document_counts = connection.execute(
                """
                SELECT COUNT(*)::int AS total,
                       COUNT(*) FILTER (WHERE status = 'ready')::int AS ready,
                       COUNT(*) FILTER (WHERE status = 'failed')::int AS failed
                FROM documents
                """
            ).fetchone()
            query_counts = connection.execute(
                """
                SELECT COUNT(*)::int AS total,
                       COUNT(*) FILTER (WHERE refused)::int AS refused
                FROM query_logs
                """
            ).fetchone()
        return {
            "documents_total": document_counts["total"],
            "documents_ready": document_counts["ready"],
            "documents_failed": document_counts["failed"],
            "queries_total": query_counts["total"],
            "queries_refused": query_counts["refused"],
        }

    def log_query(
        self,
        *,
        question: str,
        answer: str | None,
        refused: bool,
        retrieved_chunk_ids: Sequence[UUID],
        top_score: float | None,
        embed_ms: int,
        retrieve_ms: int,
        llm_ms: int,
        total_ms: int,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        model: str,
        error: str | None,
        unverified_sentence_count: int,
    ) -> None:
        """Persist the query result, retrieval, latency, usage, and error."""
        with psycopg.connect(self._database_url, connect_timeout=5) as connection:
            connection.execute(
                """
                INSERT INTO query_logs (
                  question, answer, refused, retrieved_chunk_ids, top_score,
                  embed_ms, retrieve_ms, llm_ms, total_ms, prompt_tokens,
                  completion_tokens, est_cost_usd, model, error,
                  unverified_sentence_count
                )
                VALUES (
                  %s, %s, %s, %s::uuid[], %s, %s, %s, %s, %s, %s, %s, 0, %s, %s,
                  %s
                )
                """,
                (
                    question,
                    answer,
                    refused,
                    list(retrieved_chunk_ids),
                    top_score,
                    embed_ms,
                    retrieve_ms,
                    llm_ms,
                    total_ms,
                    prompt_tokens,
                    completion_tokens,
                    model,
                    error,
                    unverified_sentence_count,
                ),
            )
