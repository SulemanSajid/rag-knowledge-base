"""PostgreSQL operations for document metadata and embedded chunks."""

from datetime import datetime
from typing import TypedDict
from uuid import UUID

import psycopg
from pgvector import Vector
from psycopg.rows import dict_row

from app.ingestion.chunker import Chunk


class DocumentRecord(TypedDict):
    """Public document fields returned by repository queries."""

    id: UUID
    filename: str
    file_type: str
    status: str
    error_message: str | None
    page_count: int | None
    uploaded_at: datetime
    chunk_count: int


_DOCUMENT_SUMMARY_QUERY = """
    SELECT d.id, d.filename, d.file_type, d.status, d.error_message,
           d.page_count, d.uploaded_at, COUNT(c.id)::int AS chunk_count
    FROM documents AS d
    LEFT JOIN chunks AS c ON c.document_id = d.id
    WHERE {where}
    GROUP BY d.id
"""


class DocumentRepository:
    """Perform document writes with chunk insertion and readiness in one txn."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def find_by_hash(self, content_hash: str) -> DocumentRecord | None:
        """Return a document matching a content hash, if one exists."""
        query = _DOCUMENT_SUMMARY_QUERY.format(where="d.content_hash = %s")
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            row = connection.execute(query, (content_hash,)).fetchone()
        return row

    def create_processing(
        self,
        filename: str,
        file_type: str,
        content_hash: str,
    ) -> UUID | None:
        """Insert a processing record; return None if another request won."""
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            row = connection.execute(
                """
                INSERT INTO documents (filename, file_type, content_hash, status)
                VALUES (%s, %s, %s, 'processing')
                ON CONFLICT (content_hash) DO NOTHING
                RETURNING id
                """,
                (filename, file_type, content_hash),
            ).fetchone()
        return row["id"] if row else None

    def get_by_id(self, document_id: UUID) -> DocumentRecord | None:
        """Return one document summary by identifier."""
        query = _DOCUMENT_SUMMARY_QUERY.format(where="d.id = %s")
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            row = connection.execute(query, (document_id,)).fetchone()
        return row

    def mark_failed(self, document_id: UUID, error_message: str) -> None:
        """Persist a failure status and a human-readable error."""
        with psycopg.connect(self._database_url, connect_timeout=5) as connection:
            connection.execute(
                """
                UPDATE documents
                SET status = 'failed', error_message = %s
                WHERE id = %s
                """,
                (error_message[:2000], document_id),
            )

    def save_chunks_and_mark_ready(
        self,
        document_id: UUID,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        embedding_model: str,
        page_count: int | None,
    ) -> None:
        """Atomically insert every chunk and mark its document ready."""
        if len(chunks) != len(embeddings):
            raise ValueError("Chunk and embedding counts do not match")

        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
        ) as connection:
            from pgvector.psycopg import register_vector

            register_vector(connection)
            with connection.cursor() as cursor:
                cursor.executemany(
                    """
                    INSERT INTO chunks (
                      document_id, chunk_index, page_number, section_title,
                      content, token_count, embedding, embedding_model
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            document_id,
                            chunk.chunk_index,
                            chunk.page_number,
                            chunk.section_title,
                            chunk.content,
                            chunk.token_count,
                            Vector(embedding),
                            embedding_model,
                        )
                        for chunk, embedding in zip(chunks, embeddings, strict=True)
                    ],
                )
                cursor.execute(
                    """
                    UPDATE documents
                    SET status = 'ready', error_message = NULL, page_count = %s
                    WHERE id = %s
                    RETURNING id
                    """,
                    (page_count, document_id),
                )
                if cursor.fetchone() is None:
                    raise LookupError(f"Document {document_id} no longer exists")

    def list_documents(self) -> list[DocumentRecord]:
        """List documents and their current chunk counts."""
        query = _DOCUMENT_SUMMARY_QUERY.format(where="TRUE") + """
            ORDER BY d.uploaded_at DESC
        """
        with psycopg.connect(
            self._database_url,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            rows = connection.execute(query).fetchall()
        return list(rows)

    def delete(self, document_id: UUID) -> bool:
        """Delete a document; its chunks are removed by the foreign-key cascade."""
        with psycopg.connect(self._database_url, connect_timeout=5) as connection:
            row = connection.execute(
                "DELETE FROM documents WHERE id = %s RETURNING id",
                (document_id,),
            ).fetchone()
        return row is not None
