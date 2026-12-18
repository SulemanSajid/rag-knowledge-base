"""Tests for the deterministic parts of the evaluation harness."""

from typing import Any
from unittest.mock import Mock

from eval.run_eval import (
    _persist_metrics,
    aggregate_metrics,
    load_questions,
    score_question,
)


def test_load_questions_validates_the_committed_evaluation_set() -> None:
    """The committed test set has 30 to 50 valid records and both answer classes."""
    questions = load_questions()

    assert len(questions) == 46
    assert sum(question["answerable"] for question in questions) == 38
    assert sum(not question["answerable"] for question in questions) == 8
    categories = {
        question_type: sum(
            question["type"] == question_type
            for question in questions
        )
        for question_type in ("factual", "multi", "keyword", "unanswerable")
    }
    assert categories == {
        "factual": 24,
        "multi": 7,
        "keyword": 7,
        "unanswerable": 8,
    }


def test_score_question_uses_rank_and_cited_evidence() -> None:
    """Scoring checks the expected source rank and the complete cited chunk."""
    question = {
        "id": "q001",
        "question": "How long is the return period?",
        "expected_answer": "30 days from delivery",
        "source_doc": "returns.pdf",
        "evidence_contains": "within 30 days of delivery",
        "type": "factual",
        "answerable": True,
    }
    response: dict[str, Any] = {
        "answer": "The return period is 30 days from delivery [2].",
        "refused": False,
        "citation_valid": True,
        "citations": [{"number": 2, "snippet": "Return period policy..."}],
        "sentence_support": [
            {
                "sentence_index": 0,
                "sentence": "The return period is 999 days from delivery [2].",
                "citation_numbers": [2],
                "supported": False,
                "missing_facts": ["999"],
            }
        ],
        "timings": {"embed_ms": 10, "retrieve_ms": 2, "llm_ms": 40, "total_ms": 52},
    }
    retrieved = [
        {"document": "other.pdf", "page": 1, "section": None, "rank": 1},
        {
            "document": "returns.pdf",
            "page": 2,
            "section": "Returns",
            "rank": 2,
            "_evidence_text": "Items may be returned within 30 days of delivery.",
        },
    ]

    result = score_question(question, response, retrieved, top_score=0.82)

    assert result["source_rank"] == 2
    assert result["reciprocal_rank"] == 0.5
    assert result["hit"] is True
    assert result["grounded"] is True
    assert result["groundedness_rate"] == 0.0
    assert result["cited_sentence_count"] == 1
    assert result["supported_sentence_count"] == 0
    assert result["exact_answer_match"] is True
    assert "_evidence_text" not in result["retrieved"][1]


def test_score_question_marks_uncited_answer_as_not_grounded() -> None:
    """Answerable responses without a valid citation fail the grounding check."""
    question = {
        "id": "q001",
        "question": "How long is the return period?",
        "expected_answer": "30 days from delivery",
        "source_doc": "returns.pdf",
        "evidence_contains": "within 30 days of delivery",
        "type": "factual",
        "answerable": True,
    }

    result = score_question(
        question,
        {
            "answer": "Customers have 30 days to return an item.",
            "refused": False,
            "citation_valid": False,
            "citations": [],
        },
        [
            {
                "document": "returns.pdf",
                "page": 1,
                "section": "Returns",
                "_evidence_text": "Items may be returned within 30 days of delivery.",
            }
        ],
    )

    assert result["grounded"] is False


def test_aggregate_metrics_reports_retrieval_refusal_and_latency() -> None:
    """Aggregate metrics use answerable and unanswerable denominators correctly."""
    answerable = {
        "type": "factual",
        "answerable": True,
        "hit": True,
        "reciprocal_rank": 0.5,
        "grounded": True,
        "exact_answer_match": True,
        "refusal_correct": True,
        "timings": {"embed_ms": 10.0, "retrieve_ms": 2.0, "llm_ms": 40.0, "total_ms": 52.0},
        "cited_sentence_count": 1,
        "supported_sentence_count": 1,
        "estimated_cost_usd": 0.0,
        "error": None,
    }
    unanswerable = {
        "type": "unanswerable",
        "answerable": False,
        "hit": False,
        "reciprocal_rank": 0.0,
        "grounded": None,
        "exact_answer_match": True,
        "refusal_correct": True,
        "timings": {"embed_ms": 20.0, "retrieve_ms": 4.0, "llm_ms": 0.0, "total_ms": 24.0},
        "cited_sentence_count": 1,
        "supported_sentence_count": 0,
        "estimated_cost_usd": 0.0,
        "error": None,
    }

    metrics = aggregate_metrics([answerable, unanswerable])

    assert metrics["hit_rate_at_k"] == 1.0
    assert metrics["mrr"] == 0.5
    assert metrics["groundedness"] == 1.0
    assert metrics["groundedness_rate"] == 0.5
    assert metrics["refusal_accuracy"] == 1.0
    assert metrics["latency_ms"]["total_ms"] == {"p50": 24.0, "p95": 52.0}
    assert metrics["average_cost_usd"] == 0
    assert metrics["category_metrics"]["factual"]["count"] == 1
    assert metrics["category_metrics"]["unanswerable"]["count"] == 1


def test_persist_metrics_stores_sentence_groundedness_rate() -> None:
    """Evaluation persistence includes the cited-sentence verification rate."""
    connection = Mock()
    metrics = {
        "latency_ms": {"total_ms": {"p50": 20.0, "p95": 40.0}},
        "hit_rate_at_k": 0.8,
        "mrr": 0.6,
        "groundedness": 0.7,
        "groundedness_rate": 0.75,
        "refusal_accuracy": 0.9,
        "average_cost_usd": 0.0,
    }

    _persist_metrics(connection, "test-config", metrics)

    query, parameters = connection.execute.call_args.args
    assert "groundedness_rate" in query
    assert parameters == ("test-config", 0.8, 0.6, 0.7, 0.75, 0.9, 20, 40, 0.0)

