"""Persist deterministic cited-sentence support metrics."""

from typing import Any

MIGRATION_VERSION = "0003_sentence_support"


def apply_sentence_support_migration(cursor: Any) -> None:
    """Add unverified-sentence counts to query and evaluation logs."""
    cursor.execute(
        """
        ALTER TABLE query_logs
        ADD COLUMN IF NOT EXISTS unverified_sentence_count INT NOT NULL DEFAULT 0
        """
    )
    cursor.execute(
        """
        ALTER TABLE eval_runs
        ADD COLUMN IF NOT EXISTS groundedness_rate REAL
        """
    )
