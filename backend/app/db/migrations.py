"""Database schema migrations."""

import psycopg

from app.db.migration_0002_embedding_dimensions import (
    MIGRATION_VERSION as EMBEDDING_DIMENSIONS_MIGRATION_VERSION,
    apply_embedding_dimensions_migration,
    check_embedding_dimension,
    embedding_configuration_needs_migration,
)
from app.db.migration_0003_sentence_support import (
    MIGRATION_VERSION as SENTENCE_SUPPORT_MIGRATION_VERSION,
    apply_sentence_support_migration,
)

INITIAL_SCHEMA = (
    "CREATE EXTENSION IF NOT EXISTS vector",
    """
    CREATE TABLE IF NOT EXISTS documents (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      filename TEXT NOT NULL,
      file_type TEXT NOT NULL,
      content_hash TEXT NOT NULL UNIQUE,
      status TEXT NOT NULL CHECK (status IN ('processing', 'ready', 'failed')),
      error_message TEXT,
      page_count INT,
      uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chunks (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
      chunk_index INT NOT NULL,
      page_number INT,
      section_title TEXT,
      content TEXT NOT NULL,
      token_count INT,
      embedding VECTOR(1536),
      embedding_model TEXT NOT NULL,
      tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
    )
    """,
    "CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops)",
    "CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv)",
    "CREATE INDEX IF NOT EXISTS chunks_document_idx ON chunks (document_id)",
    """
    CREATE TABLE IF NOT EXISTS query_logs (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      question TEXT NOT NULL,
      answer TEXT,
      refused BOOLEAN NOT NULL DEFAULT false,
      retrieved_chunk_ids UUID[],
      top_score REAL,
      embed_ms INT,
      retrieve_ms INT,
      rerank_ms INT,
      llm_ms INT,
      total_ms INT,
      prompt_tokens INT,
      completion_tokens INT,
      est_cost_usd NUMERIC(10,6),
      model TEXT,
      error TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS eval_runs (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      config_name TEXT NOT NULL,
      hit_rate REAL,
      mrr REAL,
      groundedness REAL,
      refusal_accuracy REAL,
      p50_ms INT,
      p95_ms INT,
      avg_cost_usd NUMERIC(10,6),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
)

MIGRATION_VERSION = "0001_initial_schema"


def run_migrations(
    database_url: str,
    embedding_dimensions: int = 1536,
    embedding_model: str = "text-embedding-3-small",
) -> None:
    """Apply unapplied database migrations inside a transaction."""
    with psycopg.connect(database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                  version TEXT PRIMARY KEY,
                  applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            cursor.execute(
                "SELECT version FROM schema_migrations WHERE version = %s",
                (MIGRATION_VERSION,),
            )
            if cursor.fetchone() is None:
                for statement in INITIAL_SCHEMA:
                    cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (MIGRATION_VERSION,),
                )

            cursor.execute(
                "SELECT version FROM schema_migrations WHERE version = %s",
                (EMBEDDING_DIMENSIONS_MIGRATION_VERSION,),
            )
            if cursor.fetchone() is None:
                apply_embedding_dimensions_migration(
                    cursor,
                    embedding_dimensions,
                    embedding_model,
                )
                cursor.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (EMBEDDING_DIMENSIONS_MIGRATION_VERSION,),
                )
            elif embedding_configuration_needs_migration(
                cursor,
                embedding_dimensions,
                embedding_model,
            ):
                apply_embedding_dimensions_migration(
                    cursor,
                    embedding_dimensions,
                    embedding_model,
                )

            cursor.execute(
                "SELECT version FROM schema_migrations WHERE version = %s",
                (SENTENCE_SUPPORT_MIGRATION_VERSION,),
            )
            if cursor.fetchone() is None:
                apply_sentence_support_migration(cursor)
                cursor.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s)",
                    (SENTENCE_SUPPORT_MIGRATION_VERSION,),
                )

            check_embedding_dimension(cursor, embedding_dimensions)
