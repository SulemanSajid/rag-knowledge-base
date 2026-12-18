"""Citation validation functions."""

import re
from collections.abc import Sequence
from typing import TypedDict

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
_SENTENCE_PATTERN = re.compile(
    r"(?<=[.!?])\s+(?!\[\d+\])|(?<=\])\s+(?=[A-Z0-9\"'“])"
)
_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)"
)
_DATE_PATTERN = re.compile(
    rf"\b(?:"
    rf"\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}}|"
    rf"\d{{1,2}}[-/]\d{{1,2}}[-/]\d{{2,4}}|"
    rf"{_MONTH_PATTERN}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,\s*\d{{4}})?|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH_PATTERN}\.?(?:\s+\d{{4}})?|"
    rf"{_MONTH_PATTERN}\.?\s+\d{{4}}"
    rf")\b",
    re.IGNORECASE,
)
_NUMBER_PATTERN = re.compile(
    r"(?<![\w$€£])"
    r"(?:(?:[$€£]\s*|(?:USD|EUR|GBP)\s+)?[+-]?\d[\d,]*(?:\.\d+)?"
    r"(?:\s*(?:%|percent|dollars?|euros?|pounds?|USD|EUR|GBP))?)"
    r"(?![\w])",
    re.IGNORECASE,
)
_NUMBER_WORD_PATTERN = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|billion|first|second|"
    r"third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\b",
    re.IGNORECASE,
)
_CAPITALIZED_WORD_PATTERN = re.compile(
    r"\b(?:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+(?:['’][A-Z]?[a-zà-öø-ÿ]+)*"
    r"|[A-ZÀ-ÖØ-Þ]{2,})\b"
)
_NON_NAME_WORDS = {
    "a",
    "all",
    "also",
    "although",
    "an",
    "another",
    "and",
    "annual",
    "answer",
    "available",
    "as",
    "at",
    "according",
    "after",
    "any",
    "before",
    "based",
    "benefits",
    "because",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "company",
    "contact",
    "currently",
    "customers",
    "each",
    "either",
    "eligible",
    "employees",
    "every",
    "everyone",
    "finally",
    "for",
    "following",
    "from",
    "full",
    "further",
    "given",
    "he",
    "her",
    "here",
    "how",
    "however",
    "i",
    "if",
    "including",
    "in",
    "instead",
    "it",
    "its",
    "last",
    "later",
    "many",
    "meanwhile",
    "moreover",
    "most",
    "nevertheless",
    "no",
    "note",
    "now",
    "of",
    "on",
    "once",
    "or",
    "other",
    "our",
    "overall",
    "page",
    "payment",
    "please",
    "provided",
    "refund",
    "return",
    "several",
    "she",
    "since",
    "some",
    "summary",
    "such",
    "the",
    "their",
    "them",
    "then",
    "these",
    "they",
    "there",
    "this",
    "those",
    "to",
    "total",
    "under",
    "until",
    "upon",
    "using",
    "various",
    "warranty",
    "we",
    "when",
    "where",
    "what",
    "whether",
    "which",
    "while",
    "who",
    "why",
    "you",
    "yet",
}


class SentenceSupport(TypedDict):
    """Deterministic entity-support result for one cited answer sentence."""

    sentence_index: int
    sentence: str
    citation_numbers: list[int]
    supported: bool
    missing_facts: list[str]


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


def validate_grounded_answer(
    answer: str,
    passages: Sequence[RetrievedChunk],
    cited_numbers: Sequence[int],
) -> bool:
    """Return whether every cited sentence passes the deterministic support check."""
    normalized_answer = re.sub(r"\s+", " ", answer).strip()
    if normalized_answer == REFUSAL_ANSWER:
        return True
    if not cited_numbers:
        return False
    support_results = check_sentence_support(answer, passages)
    return bool(support_results) and all(
        result["supported"] for result in support_results
    )


def _mask_spans(text: str, spans: Sequence[tuple[int, int]]) -> str:
    """Replace matched text spans with spaces while preserving source offsets."""
    characters = list(text)
    for start, end in spans:
        characters[start:end] = " " * (end - start)
    return "".join(characters)


def _extract_support_facts(sentence: str) -> list[str]:
    """Extract dates, numeric values, and likely capitalized names in order."""
    found: list[tuple[int, str]] = []
    date_matches = list(_DATE_PATTERN.finditer(sentence))
    for match in date_matches:
        found.append((match.start(), match.group(0)))

    without_dates = _mask_spans(
        sentence,
        [(match.start(), match.end()) for match in date_matches],
    )
    number_matches = list(_NUMBER_PATTERN.finditer(without_dates))
    for match in number_matches:
        fact = re.sub(r"\s+", " ", match.group(0)).strip()
        found.append((match.start(), fact))

    without_digit_numbers = _mask_spans(
        without_dates,
        [(match.start(), match.end()) for match in number_matches],
    )
    number_word_matches = list(_NUMBER_WORD_PATTERN.finditer(without_digit_numbers))
    for match in number_word_matches:
        found.append((match.start(), match.group(0)))

    without_numbers = _mask_spans(
        without_digit_numbers,
        [(match.start(), match.end()) for match in number_word_matches],
    )
    for match in _CAPITALIZED_WORD_PATTERN.finditer(without_numbers):
        fact = match.group(0)
        if fact.casefold() not in _NON_NAME_WORDS:
            found.append((match.start(), fact))

    ordered_facts: list[str] = []
    seen: set[str] = set()
    for _, fact in sorted(found):
        normalized = re.sub(r"\s+", " ", fact).strip().casefold()
        if normalized not in seen:
            ordered_facts.append(fact)
            seen.add(normalized)
    return ordered_facts


def _contains_normalized_fact(fact: str, passage: str) -> bool:
    """Match a fact case-insensitively with whitespace and token boundaries."""
    normalized_fact = re.sub(r"\s+", " ", fact).strip().casefold()
    normalized_passage = re.sub(r"\s+", " ", passage).strip().casefold()
    fact_pattern = re.compile(
        rf"(?<!\w){re.escape(normalized_fact)}(?!\w)",
    )
    return bool(fact_pattern.search(normalized_passage))


@log_stage_latency
def check_sentence_support(
    answer: str,
    passages: Sequence[RetrievedChunk],
) -> list[SentenceSupport]:
    """Check that extracted facts in each cited sentence occur in cited passages."""
    support_results: list[SentenceSupport] = []
    sentences = [
        sentence.strip()
        for sentence in _SENTENCE_PATTERN.split(answer)
        if sentence.strip()
    ]
    for sentence_index, sentence in enumerate(sentences):
        citation_numbers = list(
            dict.fromkeys(int(number) for number in _CITATION_PATTERN.findall(sentence))
        )
        if not citation_numbers:
            continue

        sentence_text = _CITATION_PATTERN.sub("", sentence)
        facts = _extract_support_facts(sentence_text)
        cited_passages = [
            passages[number - 1]["content"]
            for number in citation_numbers
            if 1 <= number <= len(passages)
        ]
        missing_facts = [
            fact
            for fact in facts
            if not any(
                _contains_normalized_fact(fact, passage)
                for passage in cited_passages
            )
        ]
        support_results.append(
            {
                "sentence_index": sentence_index,
                "sentence": sentence,
                "citation_numbers": citation_numbers,
                "supported": not missing_facts,
                "missing_facts": missing_facts,
            }
        )
    return support_results
