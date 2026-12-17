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
    r"in\s+(?:the\s+)?provided documents?\b[.!?]$",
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


_STOPWORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "to",
    "was",
    "were",
    "with",
}


def validate_grounded_answer(
    answer: str,
    passages: Sequence[RetrievedChunk],
    cited_numbers: Sequence[int],
) -> bool:
    """Require answer content to cite a passage with matching meaningful words."""
    normalized_answer = re.sub(r"\s+", " ", answer).strip()
    if not normalized_answer or normalized_answer == REFUSAL_ANSWER:
        return normalized_answer == REFUSAL_ANSWER
    if not cited_numbers:
        return False

    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+", normalized_answer)
        if sentence.strip()
    ]
    for sentence in sentences:
        citation_matches = {
            int(match)
            for match in re.findall(r"\[(\d+)\]", sentence)
        }
        sentence_text = re.sub(r"\[\d+\]", "", sentence)
        answer_words = {
            word
            for word in re.findall(r"[a-z0-9]+", sentence_text.casefold())
            if len(word) > 2 and word not in _STOPWORDS
        }
        if len(answer_words) < 2:
            continue
        if not citation_matches:
            return False

        evidence_supported = False
        for number in citation_matches:
            if 1 <= number <= len(passages):
                evidence = re.findall(
                    r"[a-z0-9]+",
                    passages[number - 1]["content"].casefold(),
                )
                evidence_words = {
                    word
                    for word in evidence
                    if len(word) > 2 and word not in _STOPWORDS
                }
                overlap = len(answer_words & evidence_words)
                required = max(2, int(len(answer_words) * 0.35))
                if overlap >= required:
                    evidence_supported = True
                    break
        if not evidence_supported:
            return False
    return True
