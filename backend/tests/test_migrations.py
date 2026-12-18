"""Tests for incremental database schema migrations."""

from unittest.mock import Mock

from app.db.migration_0003_sentence_support import (
    apply_sentence_support_migration,
)


def test_sentence_support_migration_adds_query_and_eval_metrics() -> None:
    """Query logs gain unverified counts and eval runs gain groundedness rate."""
    cursor = Mock()

    apply_sentence_support_migration(cursor)

    statements = [call.args[0] for call in cursor.execute.call_args_list]
    assert any(
        "query_logs" in statement and "unverified_sentence_count" in statement
        for statement in statements
    )
    assert any(
        "eval_runs" in statement and "groundedness_rate" in statement
        for statement in statements
    )
