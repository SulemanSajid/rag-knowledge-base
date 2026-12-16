"""Text cleanup and extraction-quality checks."""

from collections import Counter
from dataclasses import dataclass
import logging
import math
import re
from typing import Sequence

from app.logging import log_stage_latency
from app.ingestion.parsers import ParsedRecord, normalize_extracted_text

logger = logging.getLogger(__name__)
MIN_EXTRACTED_CHARACTERS = 100


@dataclass(frozen=True)
class CleaningResult:
    """Cleaned parser records and an explicit low-text extraction flag."""

    records: list[ParsedRecord]
    flagged: bool
    warning: str | None


def _normalized_line(line: str) -> str:
    """Normalize a line for repeated-header/footer comparison."""
    return re.sub(r"\s+", " ", line).strip().casefold()


def _repeated_boundary_lines(records: Sequence[ParsedRecord]) -> set[str]:
    """Find lines repeated near the top or bottom of multiple page records."""
    page_records = [record for record in records if record["page_number"] is not None]
    if len(page_records) < 2:
        return set()

    boundary_lines: list[str] = []
    for record in page_records:
        lines = [line.strip() for line in record["text"].splitlines() if line.strip()]
        page_boundary_lines = lines[:2] + lines[-2:]
        boundary_lines.extend({_normalized_line(line) for line in page_boundary_lines})

    counts = Counter(boundary_lines)
    minimum_occurrences = max(2, math.ceil(len(page_records) / 2))
    return {
        line
        for line, count in counts.items()
        if line and count >= minimum_occurrences
    }


@log_stage_latency
def clean_records(
    records: Sequence[ParsedRecord],
    *,
    source_file: str | None = None,
    min_text_characters: int = MIN_EXTRACTED_CHARACTERS,
) -> CleaningResult:
    """Clean parser output, remove repeated page furniture, and flag low text."""
    if min_text_characters < 0:
        raise ValueError("min_text_characters cannot be negative")

    repeated_lines = _repeated_boundary_lines(records)
    cleaned_records: list[ParsedRecord] = []
    for record in records:
        cleaned_text = normalize_extracted_text(record["text"])
        if repeated_lines:
            cleaned_text = "\n".join(
                line
                for line in cleaned_text.splitlines()
                if _normalized_line(line) not in repeated_lines
            ).strip()
        cleaned_records.append(
            {
                **record,
                "text": cleaned_text,
            }
        )

    extracted_characters = sum(len(record["text"]) for record in cleaned_records)
    flagged = extracted_characters < min_text_characters
    warning = None
    if flagged:
        file_name = (
            source_file
            or (cleaned_records[0]["source_file"] if cleaned_records else "<unknown>")
        )
        warning = (
            f"Little or no text extracted from {file_name}: "
            f"{extracted_characters} characters (minimum {min_text_characters})"
        )
        logger.warning("%s", warning)

    return CleaningResult(
        records=cleaned_records,
        flagged=flagged,
        warning=warning,
    )
