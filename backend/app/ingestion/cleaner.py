"""Text cleanup and extraction-quality checks."""

from collections import defaultdict
from dataclasses import dataclass
import logging
import re
from statistics import median
from typing import Sequence

from app.logging import log_stage_latency
from app.ingestion.parsers import (
    ParsedRecord,
    TextLineMetadata,
    normalize_extracted_text,
)

logger = logging.getLogger(__name__)
MIN_EXTRACTED_CHARACTERS = 100
_PAGE_NUMBER = re.compile(
    r"^(?:page\s+\d+(?:\s+of\s+\d+)?|\d+\s+of\s+\d+|-\s*\d+\s*-)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CleaningResult:
    """Cleaned parser records and an explicit low-text extraction flag."""

    records: list[ParsedRecord]
    flagged: bool
    warning: str | None


def _normalized_line(line: str) -> str:
    """Normalize spacing, case, and digits for repeated-line comparison."""
    normalized = re.sub(r"\s+", " ", line).strip().casefold()
    return re.sub(r"\d+", "#", normalized)


def _is_margin_line(line: TextLineMetadata) -> bool:
    """Check whether a PDF line is positioned in its page's top or bottom margin."""
    return (
        line["y0"] <= line["page_height"] * 0.08
        or line["y1"] >= line["page_height"] * 0.92
    )


def _repeated_boundary_lines(records: Sequence[ParsedRecord]) -> set[str]:
    """Find normalized lines repeated on enough pages and only in page margins."""
    page_records = [record for record in records if record["page_number"] is not None]
    if len(page_records) < 2:
        return set()

    pages_by_line: dict[str, set[int]] = defaultdict(set)
    for record in page_records:
        page_number = record["page_number"]
        if page_number is None:
            continue
        for line in record["layout"]:
            if line["is_table"]:
                continue
            normalized = _normalized_line(line["text"])
            if normalized and _is_margin_line(line):
                pages_by_line[normalized].add(page_number)

    page_count = len({record["page_number"] for record in page_records})
    return {
        line
        for line, pages in pages_by_line.items()
        if len(pages) >= 2
        and (len(pages) / page_count >= 0.6 or len(pages) == page_count)
    }


def _body_font_size(records: Sequence[ParsedRecord]) -> float | None:
    """Estimate body font size without margin furniture or table cells."""
    sizes = [
        line["font_size"]
        for record in records
        for line in record["layout"]
        if not line["is_table"] and not _is_margin_line(line) and line["font_size"] > 0
    ]
    return median(sizes) if sizes else None


def _layout_text(layout: Sequence[TextLineMetadata]) -> str:
    """Rebuild page text in block order from retained PDF lines."""
    blocks: dict[int, list[str]] = {}
    for line in layout:
        if line["is_table"]:
            continue
        blocks.setdefault(line["block_index"], []).append(line["text"])
    return "\n\n".join("\n".join(lines) for lines in blocks.values())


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
    body_font_size = _body_font_size(records)
    cleaned_records: list[ParsedRecord] = []
    for record in records:
        layout = record["layout"]
        if layout:
            cleaned_layout = [
                line
                for line in layout
                if line["is_table"]
                or not (
                    _is_margin_line(line)
                    and (
                        _normalized_line(line["text"]) in repeated_lines
                        or bool(_PAGE_NUMBER.fullmatch(line["text"].strip()))
                        or (
                            body_font_size is not None
                            and line["font_size"] < body_font_size
                        )
                    )
                )
            ]
            cleaned_text = normalize_extracted_text(_layout_text(cleaned_layout))
        else:
            cleaned_layout = []
            cleaned_text = normalize_extracted_text(record["text"])
        cleaned_records.append(
            {
                **record,
                "text": cleaned_text,
                "layout": cleaned_layout,
            }
        )

    extracted_characters = sum(
        len(record["text"])
        + sum(
            len(line["text"])
            for line in record["layout"]
            if line["is_table"]
        )
        for record in cleaned_records
    )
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
