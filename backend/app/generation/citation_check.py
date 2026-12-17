"""Citation validation functions."""

import re
from collections.abc import Sequence

from app.generation.prompts import REFUSAL_ANSWER
from app.logging import log_stage_latency
from app.retrieval.vector import RetrievedChunk

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_REFUSAL_VARIANT_PATTERN = re.compile(
    r"(?:i\s+)?could not find\b.*\bin\s+(?:the\s+)?provided documents?\b"
    r"[.!]?",
    re.IGNORECASE,
)
_MISSING_FACT_PATTERN = re.compile(
    r"^(?:the\s+)?[^.!?]{1,160}\b(?:is|are)\s+not\s+"
    r"(?:explicitly\s+)?(?:stated|mentioned|specified|found|available)\s+"
    r"in\s+(?:the\s+)?provided documents?\b[.!?]",
    re.IGNORECASE,
)


@log_stage_latency
def normalize_refusal(answer: str) -> str:
    """Canonicalize a standalone, clear paraphrase of the required refusal."""
    normalized = re.sub(r"\s+", " ", answer).strip()
    if _REFUSAL_VARIANT_PATTERN.fullmatch(normalized) or _MISSING_FACT_PATTERN.match(
        normalized
    ):
        return REFUSAL_ANSWER
    return answer


@log_stage_latency
def validate_citations(
    answer: str,
    passages: Sequence[RetrievedChunk],
) -> tuple[str, list[int], list[int]]:
    """Remove citations outside the retrieved range and report citation numbers."""
    valid_numbers = set(range(1, len(passages) + 1))
    cited_numbers: list[int] = []
    invalid_numbers: list[int] = []

    def replace_invalid(match: re.Match[str]) -> str:
        number = int(match.group(1))
        if number in valid_numbers:
            if number not in cited_numbers:
                cited_numbers.append(number)
            return match.group(0)
        if number not in invalid_numbers:
            invalid_numbers.append(number)
        return ""

    cleaned_answer = _CITATION_PATTERN.sub(replace_invalid, answer)
    cleaned_answer = re.sub(r"[ \t]+([,.;:!?])", r"\1", cleaned_answer)
    cleaned_answer = re.sub(r"[ \t]{2,}", " ", cleaned_answer).strip()
    return cleaned_answer, cited_numbers, invalid_numbers
