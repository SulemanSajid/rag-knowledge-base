"""Citation validation functions."""

import re
from collections.abc import Sequence

from app.logging import log_stage_latency
from app.retrieval.vector import RetrievedChunk

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")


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
