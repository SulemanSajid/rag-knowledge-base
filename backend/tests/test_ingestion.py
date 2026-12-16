"""Unit tests for document parsing, cleaning, and chunking."""

import os
from pathlib import Path
from typing import Callable
import uuid

import pytest
from _pytest.logging import LogCaptureFixture

from app.ingestion.chunker import chunk_records
from app.ingestion.cleaner import clean_records
from app.ingestion.parsers import (
    ParsedRecord,
    parse_csv,
    parse_document,
    parse_eml,
    parse_pdf,
    parse_txt,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DATA = Path(
    os.environ.get("SAMPLE_DATA_DIR", str(REPOSITORY_ROOT / "sample_data"))
)
EXPECTED_RECORD_FIELDS = {"text", "page_number", "section", "source_file"}


@pytest.mark.parametrize(
    ("parser", "filename"),
    [
        (parse_pdf, "employee_handbook.pdf"),
        (parse_txt, "faq_customer_support.txt"),
        (parse_csv, "product_catalog.csv"),
        (parse_eml, "email_supplier_quote.eml"),
    ],
)
def test_sample_parsers_return_common_records(
    parser: Callable[[str | Path], list[ParsedRecord]], filename: str
) -> None:
    """Each supported parser returns records with the same four fields."""
    records = parser(SAMPLE_DATA / filename)

    assert records
    assert all(set(record) == EXPECTED_RECORD_FIELDS for record in records)
    assert all(record["source_file"] == filename for record in records)
    assert any(record["text"].strip() for record in records)


def test_parse_document_selects_parser_from_extension() -> None:
    """The dispatch helper parses a representative sample file."""
    records = parse_document(SAMPLE_DATA / "email_supplier_quote.eml")

    assert "12,000 meters" in records[0]["text"]
    assert records[0]["section"] == "Quote 7741 - Ripstop nylon for Summit 2"


def test_parse_document_rejects_unsupported_extensions(tmp_path: Path) -> None:
    """Unsupported file types fail explicitly."""
    unsupported = tmp_path / "notice.docx"
    unsupported.write_text("not parsed in this phase", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported document type"):
        parse_document(unsupported)


def test_scanned_sample_pdf_is_flagged(caplog: LogCaptureFixture) -> None:
    """The image-only sample PDF is flagged and produces a warning."""
    records = parse_pdf(SAMPLE_DATA / "scanned_store_notice.pdf")

    result = clean_records(records)

    assert result.flagged
    assert result.warning is not None
    assert "scanned_store_notice.pdf" in caplog.text


def test_cleaner_removes_repeated_furniture_and_fixes_wrapped_words() -> None:
    """Repeated page headers/footers and line-wrap artifacts are cleaned."""
    records: list[ParsedRecord] = [
        {
            "text": "Trailhead Gear\nPage one has water-\nproof fabric.\nConfidential",
            "page_number": 1,
            "section": None,
            "source_file": "guide.pdf",
        },
        {
            "text": "Trailhead Gear\nPage two has more content.\nConfidential",
            "page_number": 2,
            "section": None,
            "source_file": "guide.pdf",
        },
    ]

    result = clean_records(records, min_text_characters=1)

    assert not result.flagged
    assert result.records[0]["text"] == "Page one has waterproof fabric."
    assert result.records[1]["text"] == "Page two has more content."


def test_cleaner_flags_empty_extraction() -> None:
    """Empty extracted text is surfaced as a flagged result."""
    records: list[ParsedRecord] = [
        {
            "text": "",
            "page_number": None,
            "section": None,
            "source_file": "empty.txt",
        }
    ]

    result = clean_records(records)

    assert result.flagged
    assert result.warning is not None


def test_chunker_keeps_metadata_and_token_overlap() -> None:
    """Chunks stay within the configured size and retain requested metadata."""
    document_id = uuid.uuid4()
    content = "\n\n".join(
        f"Paragraph {index}: " + ("trailhead gear policy details " * 7)
        for index in range(12)
    )
    records: list[ParsedRecord] = [
        {
            "text": content,
            "page_number": 4,
            "section": "Warranty",
            "source_file": "guide.pdf",
        }
    ]

    chunks = chunk_records(records, document_id, max_tokens=50, overlap_ratio=0.12)

    assert len(chunks) > 1
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.document_id == document_id for chunk in chunks)
    assert all(chunk.page_number == 4 for chunk in chunks)
    assert all(chunk.section_title == "Warranty" for chunk in chunks)
    assert all(chunk.token_count <= 50 for chunk in chunks)
    assert all(chunk.content for chunk in chunks)


def test_chunker_splits_a_single_oversized_paragraph() -> None:
    """A long paragraph is split into bounded overlapping chunks."""
    record: ParsedRecord = {
        "text": " ".join(f"word{index}" for index in range(220)),
        "page_number": 1,
        "section": "Long section",
        "source_file": "long.txt",
    }

    chunks = chunk_records([record], "doc-1", max_tokens=40, overlap_ratio=0.1)

    assert len(chunks) > 1
    assert all(chunk.token_count <= 40 for chunk in chunks)
    assert chunks[0].content != chunks[1].content
    first_words = chunks[0].content.split()
    second_words = chunks[1].content.split()
    assert any(first_words[-size:] == second_words[:size] for size in range(1, 6))


def test_chunker_validates_options() -> None:
    """Invalid chunk sizing options fail rather than producing malformed output."""
    record: ParsedRecord = {
        "text": "one paragraph",
        "page_number": None,
        "section": None,
        "source_file": "one.txt",
    }

    with pytest.raises(ValueError, match="max_tokens"):
        chunk_records([record], "doc-1", max_tokens=0)
    with pytest.raises(ValueError, match="overlap_ratio"):
        chunk_records([record], "doc-1", overlap_ratio=1.0)
