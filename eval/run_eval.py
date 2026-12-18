"""Run the question set against the query API and save reproducible metrics."""

import argparse
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
from typing import Any, TypedDict, cast

import httpx
import psycopg
from psycopg.rows import dict_row

EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_QUESTIONS = EVAL_DIR / "questions.jsonl"
RESULTS_DIR = EVAL_DIR / "results"
_TIMING_STAGES = ("embed_ms", "retrieve_ms", "llm_ms", "total_ms")


class EvaluationQuestion(TypedDict):
    """One hand-authored question and its evaluation evidence."""

    id: str
    question: str
    expected_answer: str
    source_doc: str | None
    evidence_contains: str | None
    type: str
    answerable: bool


def load_questions(path: Path = DEFAULT_QUESTIONS) -> list[EvaluationQuestion]:
    """Load and validate the 30-to-50 question JSONL evaluation set."""
    questions: list[EvaluationQuestion] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            question = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON") from exc
        if not isinstance(question, dict):
            raise ValueError(f"{path}:{line_number}: expected a JSON object")
        if (
            not isinstance(question.get("id"), str)
            or not isinstance(question.get("question"), str)
            or not isinstance(question.get("expected_answer"), str)
            or not isinstance(question.get("answerable"), bool)
        ):
            raise ValueError(f"{path}:{line_number}: missing required question fields")
        if question["answerable"] and (
            not isinstance(question.get("source_doc"), str)
            or not isinstance(question.get("evidence_contains"), str)
        ):
            raise ValueError(
                f"{path}:{line_number}: answerable questions need source_doc "
                "and evidence_contains"
            )
        if question.get("type") not in {
            "factual",
            "multi",
            "keyword",
            "unanswerable",
        }:
            raise ValueError(
                f"{path}:{line_number}: invalid question type "
                f"{question.get('type')!r}"
            )
        questions.append(cast(EvaluationQuestion, question))

    if not 30 <= len(questions) <= 50:
        raise ValueError(
            f"Expected 30 to 50 evaluation questions; found {len(questions)}"
        )
    return questions


def _normalize(text: str) -> str:
    """Normalize text for a strict expected-answer substring check."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", text.casefold())).strip()


def score_question(
    question: EvaluationQuestion,
    response: Mapping[str, Any] | None,
    retrieved: Sequence[Mapping[str, Any]],
    *,
    top_score: float | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Score one API result using source rank, evidence, and refusal labels."""
    source_doc = question["source_doc"]
    source_rank = next(
        (
            rank
            for rank, passage in enumerate(retrieved, 1)
            if source_doc is not None
            and str(passage["document"]).casefold() == source_doc.casefold()
        ),
        None,
    )
    answer = response.get("answer") if response is not None else None
    refused = response.get("refused") if response is not None else None
    citations = response.get("citations", []) if response is not None else []
    sentence_support = (
        response.get("sentence_support", []) if response is not None else []
    )
    if not isinstance(sentence_support, list):
        sentence_support = []
    support_results = [
        support
        for support in sentence_support
        if isinstance(support, dict) and isinstance(support.get("supported"), bool)
    ]
    supported_sentence_count = sum(
        support["supported"] for support in support_results
    )
    groundedness_rate = (
        supported_sentence_count / len(support_results)
        if support_results
        else None
    )
    citation_valid = (
        response.get("citation_valid") is True if response is not None else False
    )
    evidence = question["evidence_contains"]
    grounded: bool | None = None
    if question["answerable"]:
        grounded = False
        if citation_valid and isinstance(evidence, str):
            grounded = any(
                isinstance(citation, dict)
                and isinstance(citation.get("number"), int)
                and 1 <= citation["number"] <= len(retrieved)
                and evidence.casefold()
                in str(
                    retrieved[citation["number"] - 1].get(
                        "_evidence_text",
                        citation.get("snippet", ""),
                    )
                ).casefold()
                for citation in citations
            )
    expected_answer = _normalize(question["expected_answer"])
    normalized_answer = _normalize(answer) if isinstance(answer, str) else ""
    timings: dict[str, float] = {}
    if response is not None:
        response_timings = response.get("timings", {})
        if isinstance(response_timings, dict):
            timings = {
                stage: float(response_timings[stage])
                for stage in _TIMING_STAGES
                if isinstance(response_timings.get(stage), (int, float))
            }

    return {
        "id": question["id"],
        "question": question["question"],
        "type": question["type"],
        "expected_answer": question["expected_answer"],
        "answer": answer,
        "answerable": question["answerable"],
        "refused": refused,
        "refusal_correct": (
            refused is (not question["answerable"])
            if isinstance(refused, bool)
            else False
        ),
        "exact_answer_match": bool(
            expected_answer and expected_answer in normalized_answer
        ),
        "expected_source": source_doc,
        "retrieved": [
            {
                key: value
                for key, value in passage.items()
                if key != "_evidence_text"
            }
            for passage in retrieved
        ],
        "source_rank": source_rank,
        "hit": source_rank is not None,
        "reciprocal_rank": 1 / source_rank if source_rank is not None else 0.0,
        "citation_valid": citation_valid,
        "sentence_support": sentence_support,
        "groundedness_rate": groundedness_rate,
        "cited_sentence_count": len(support_results),
        "supported_sentence_count": supported_sentence_count,
        "grounded": grounded,
        "citations": citations,
        "top_score": top_score,
        "timings": timings,
        "estimated_cost_usd": 0.0,
        "error": error,
    }


def _percentile(values: Sequence[float], percentile: float) -> float | None:
    """Return a nearest-rank percentile, or None when no values were recorded."""
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return round(ordered[index], 3)


def aggregate_metrics(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Calculate retrieval, groundedness, refusal, latency, and cost metrics."""
    answerable = [result for result in results if result["answerable"]]
    denominator = len(answerable)
    count = len(results)
    cited_sentence_count = sum(
        int(result.get("cited_sentence_count", 0)) for result in results
    )
    supported_sentence_count = sum(
        int(result.get("supported_sentence_count", 0)) for result in results
    )
    stage_latencies = {
        stage: [
            float(result["timings"][stage])
            for result in results
            if stage in result["timings"]
        ]
        for stage in _TIMING_STAGES
    }
    average_cost = (
        sum(float(result["estimated_cost_usd"]) for result in results) / count
        if count
        else None
    )
    category_metrics: dict[str, dict[str, float | int]] = {}
    for question_type in ("factual", "multi", "keyword", "unanswerable"):
        category_results = [
            result for result in results if result.get("type") == question_type
        ]
        if category_results:
            category_metrics[question_type] = {
                "count": len(category_results),
                "exact_answer_match": (
                    sum(bool(result["exact_answer_match"]) for result in category_results)
                    / len(category_results)
                ),
                "refusal_correct": (
                    sum(bool(result["refusal_correct"]) for result in category_results)
                    / len(category_results)
                ),
            }
    return {
        "question_count": count,
        "answerable_count": denominator,
        "hit_rate_at_k": (
            sum(bool(result["hit"]) for result in answerable) / denominator
            if denominator
            else None
        ),
        "mrr": (
            sum(float(result["reciprocal_rank"]) for result in answerable)
            / denominator
            if denominator
            else None
        ),
        "groundedness": (
            sum(bool(result["grounded"]) for result in answerable) / denominator
            if denominator
            else None
        ),
        "groundedness_rate": (
            supported_sentence_count / cited_sentence_count
            if cited_sentence_count
            else None
        ),
        "exact_answer_match_rate": (
            sum(bool(result["exact_answer_match"]) for result in results) / count
            if count
            else None
        ),
        "refusal_accuracy": (
            sum(bool(result["refusal_correct"]) for result in results) / count
            if count
            else None
        ),
        "latency_ms": {
            stage: {
                "p50": _percentile(values, 0.50),
                "p95": _percentile(values, 0.95),
            }
            for stage, values in stage_latencies.items()
        },
        "average_cost_usd": average_cost,
        "error_count": sum(result["error"] is not None for result in results),
        "category_metrics": category_metrics,
    }


def _latest_retrieval(
    connection: psycopg.Connection[dict[str, Any]],
    question: str,
) -> tuple[list[dict[str, Any]], float | None]:
    """Read the just-written query log and recover ranked source metadata."""
    log_entry = connection.execute(
        """
        SELECT retrieved_chunk_ids, top_score
        FROM query_logs
        WHERE question = %s
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (question,),
    ).fetchone()
    if log_entry is None:
        raise LookupError("The query API did not write a query log")
    chunk_ids = log_entry["retrieved_chunk_ids"] or []
    if not chunk_ids:
        return [], log_entry["top_score"]
    rows = connection.execute(
        """
        SELECT documents.filename AS document,
               chunks.page_number AS page,
               chunks.section_title AS section,
               chunks.content AS _evidence_text,
               retrieved.ord AS rank
        FROM unnest(%s::uuid[]) WITH ORDINALITY AS retrieved(chunk_id, ord)
        JOIN chunks ON chunks.id = retrieved.chunk_id
        JOIN documents ON documents.id = chunks.document_id
        ORDER BY retrieved.ord
        """,
        (chunk_ids,),
    ).fetchall()
    return list(rows), log_entry["top_score"]


def _persist_metrics(
    connection: psycopg.Connection[Any],
    config_name: str,
    metrics: Mapping[str, Any],
) -> None:
    """Store the aggregate run in the existing eval_runs table."""
    latency = metrics["latency_ms"]["total_ms"]
    p50_ms = round(latency["p50"]) if latency["p50"] is not None else None
    p95_ms = round(latency["p95"]) if latency["p95"] is not None else None
    connection.execute(
        """
        INSERT INTO eval_runs (
          config_name, hit_rate, mrr, groundedness, groundedness_rate,
          refusal_accuracy,
          p50_ms, p95_ms, avg_cost_usd
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            config_name,
            metrics["hit_rate_at_k"],
            metrics["mrr"],
            metrics["groundedness"],
            metrics["groundedness_rate"],
            metrics["refusal_accuracy"],
            p50_ms,
            p95_ms,
            metrics["average_cost_usd"],
        ),
    )


def run_evaluation(arguments: argparse.Namespace) -> tuple[dict[str, Any], Path]:
    """Execute questions serially, save per-question output, and persist metrics."""
    questions = load_questions(arguments.questions)
    if arguments.limit is not None:
        if arguments.limit < 1:
            raise ValueError("--limit must be positive")
        questions = questions[: arguments.limit]

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("DATABASE_URL is required to read retrieval query logs")

    config_name = arguments.config_name or "vector-only-ollama"
    effective_top_k = (
        arguments.top_k
        if arguments.top_k is not None
        else int(os.getenv("RETRIEVAL_TOP_K", "8"))
    )
    results: list[dict[str, Any]] = []
    with httpx.Client(
        base_url=arguments.base_url.rstrip("/"),
        timeout=arguments.timeout,
        headers=(
            {"X-API-Key": os.getenv("API_KEY", "")}
            if os.getenv("API_KEY", "").strip()
            else {}
        ),
    ) as client, psycopg.connect(database_url, row_factory=dict_row) as connection:
        for question in questions:
            request_body: dict[str, Any] = {"question": question["question"]}
            if arguments.top_k is not None:
                request_body["top_k"] = arguments.top_k

            response_data: Mapping[str, Any] | None = None
            error: str | None = None
            try:
                response = client.post("/query", json=request_body)
                if response.is_success:
                    body = response.json()
                    if not isinstance(body, dict):
                        raise ValueError("Query API response must be a JSON object")
                    response_data = body
                else:
                    error = f"HTTP {response.status_code}: {response.text}"
            except (httpx.HTTPError, ValueError) as exc:
                error = f"{type(exc).__name__}: {exc}"

            try:
                retrieved, top_score = _latest_retrieval(
                    connection,
                    question["question"],
                )
            except LookupError as exc:
                retrieved, top_score = [], None
                error = error or str(exc)
            results.append(
                score_question(
                    question,
                    response_data,
                    retrieved,
                    top_score=top_score,
                    error=error,
                )
            )

    metrics = aggregate_metrics(results)
    report = {
        "config_name": config_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "top_k": effective_top_k,
        "metrics": metrics,
        "results": results,
    }
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_path = arguments.output or RESULTS_DIR / f"eval_{timestamp}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if not arguments.no_persist:
        with psycopg.connect(database_url) as connection:
            _persist_metrics(connection, config_name, metrics)
    return report, output_path


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse evaluation runner options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--config-name")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-persist", action="store_true")
    parser.add_argument(
        "--fail-under-groundedness",
        type=float,
        help="Exit non-zero when groundedness falls below this threshold.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and print a concise metrics summary."""
    try:
        report, output_path = run_evaluation(_parse_args(argv))
    except (OSError, ValueError, psycopg.Error) as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"output": str(output_path), "metrics": report["metrics"]}, indent=2))
    arguments = _parse_args(argv)
    if report["metrics"]["error_count"]:
        return 1
    threshold = arguments.fail_under_groundedness
    if threshold is not None:
        groundedness = report["metrics"]["groundedness"]
        if groundedness is None or groundedness < threshold:
            print(
                f"Groundedness {groundedness} is below threshold {threshold}",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
