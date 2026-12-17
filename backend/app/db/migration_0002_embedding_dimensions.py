"""Migrate chunk vectors to the configured model and dimension."""

from typing import Any


MIGRATION_VERSION = "0002_embedding_dimensions"


def apply_embedding_dimensions_migration(
    cursor: Any,
    embedding_dimensions: int,
    embedding_model: str,
) -> None:
    """Resize the vector column and rebuild its cosine HNSW index."""
    if not 1 <= embedding_dimensions <= 2000:
        raise ValueError(
            "EMBEDDING_DIMENSIONS must be between 1 and 2000 for the HNSW index"
        )
    if not embedding_model.strip():
        raise ValueError("EMBEDDING_MODEL cannot be empty")

    cursor.execute("DROP INDEX IF EXISTS chunks_embedding_idx")
    cursor.execute(
        """
        UPDATE chunks
        SET embedding = NULL
        WHERE embedding_model <> %s
           OR (
             embedding IS NOT NULL
             AND vector_dims(embedding) <> %s
           )
        """,
        (embedding_model, embedding_dimensions),
    )
    cursor.execute(
        f"""
        ALTER TABLE chunks
        ALTER COLUMN embedding TYPE vector({embedding_dimensions})
        USING embedding::vector({embedding_dimensions})
        """
    )
    cursor.execute(
        """
        CREATE INDEX chunks_embedding_idx
        ON chunks USING hnsw (embedding vector_cosine_ops)
        """
    )


def check_embedding_dimension(cursor: Any, embedding_dimensions: int) -> None:
    """Fail fast when the database vector type differs from configuration."""
    cursor.execute(
        """
        SELECT format_type(attribute.atttypid, attribute.atttypmod)
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid = 'chunks'::regclass
          AND attribute.attname = 'embedding'
          AND NOT attribute.attisdropped
        """
    )
    row = cursor.fetchone()
    expected_type = f"vector({embedding_dimensions})"
    actual_type = row[0] if row else None
    if actual_type != expected_type:
        actual = actual_type or "missing column"
        raise RuntimeError(
            f"Database chunks.embedding is {actual}, but "
            f"EMBEDDING_DIMENSIONS={embedding_dimensions} requires "
            f"{expected_type}. Apply a migration for the configured dimension."
        )


def embedding_configuration_needs_migration(
    cursor: Any,
    embedding_dimensions: int,
    embedding_model: str,
) -> bool:
    """Return whether the vector column or stored model differs from config."""
    cursor.execute(
        """
        SELECT format_type(attribute.atttypid, attribute.atttypmod)
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid = 'chunks'::regclass
          AND attribute.attname = 'embedding'
          AND NOT attribute.attisdropped
        """
    )
    row = cursor.fetchone()
    actual_type = row[0] if row else None
    if actual_type != f"vector({embedding_dimensions})":
        return True

    cursor.execute(
        """
        SELECT EXISTS (
          SELECT 1
          FROM chunks
          WHERE embedding_model <> %s
             OR (
               embedding IS NOT NULL
               AND vector_dims(embedding) <> %s
             )
        )
        """,
        (embedding_model, embedding_dimensions),
    )
    mismatch_row = cursor.fetchone()
    return bool(mismatch_row and mismatch_row[0])
