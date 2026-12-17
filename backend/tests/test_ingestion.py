"""Unit tests for document parsing, cleaning, and chunking."""

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Callable
import uuid

import pytest
from _pytest.logging import LogCaptureFixture

from app.ingestion.chunker import Chunk, _ENCODING, _merge_small_chunks, chunk_records
from app.ingestion.cleaner import clean_records
from app.ingestion.parsers import (
    ParsedRecord,
    TextLineMetadata,
    parse_csv,
    parse_docx,
    parse_document,
    parse_eml,
    parse_pdf,
    parse_txt,
)
from scripts.inspect_ingestion import main as inspect_ingestion

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DATA = Path(
    os.environ.get("SAMPLE_DATA_DIR", str(REPOSITORY_ROOT / "sample_data"))
)
EVAL_DIR = Path(os.environ.get("EVAL_DIR", str(REPOSITORY_ROOT / "eval")))
EXPECTED_RECORD_FIELDS = {
    "text",
    "page_number",
    "section",
    "source_file",
    "layout",
}


def _pdf_line(
    text: str,
    block_index: int,
    y0: float,
    *,
    font_size: float = 10.0,
    bold: bool = False,
) -> TextLineMetadata:
    """Create positioned PDF line metadata for focused cleaner tests."""
    return {
        "text": text,
        "block_index": block_index,
        "y0": y0,
        "y1": y0 + 10,
        "page_height": 792,
        "font_size": font_size,
        "bold": bold,
        "is_table": False,
    }


@pytest.mark.parametrize(
    ("parser", "filename"),
    [
        (parse_pdf, "employee_handbook.pdf"),
        (parse_docx, "docx_heading_fixture.docx"),
        (parse_txt, "faq_customer_support.txt"),
        (parse_csv, "product_catalog.csv"),
        (parse_eml, "email_supplier_quote.eml"),
    ],
)
def test_sample_parsers_return_common_records(
    parser: Callable[[str | Path], list[ParsedRecord]], filename: str
) -> None:
    """Each supported parser returns the shared extracted-text record shape."""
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


def test_docx_parser_uses_paragraph_heading_styles() -> None:
    """DOCX records group paragraphs under their styled section headings."""
    records = parse_docx(SAMPLE_DATA / "docx_heading_fixture.docx")

    assert [record["section"] for record in records] == [
        "Warranty coverage",
        "Claim process",
    ]
    assert all(record["section"] in record["text"] for record in records)


def test_csv_chunks_repeat_header_and_keep_each_ticket_row_whole() -> None:
    """CSV chunks contain complete, unique ticket rows with no overlap."""
    records = clean_records(parse_csv(SAMPLE_DATA / "support_tickets_q2.csv")).records
    header, *source_rows = records[0]["text"].splitlines()
    expected_ids = Counter(
        ticket_id
        for row in source_rows
        for ticket_id in re.findall(r"T-\d+", row)
    )

    chunks = chunk_records(
        records,
        "support-tickets",
        max_tokens=20,
        overlap_ratio=0.5,
    )
    observed_ids: list[str] = []

    assert len(chunks) >= 2
    for chunk in chunks:
        lines = chunk.content.splitlines()
        rows = lines[1:]
        row_numbers: list[int] = []
        for row in rows:
            match = re.match(r"Row (\d+):", row)
            assert match is not None
            row_numbers.append(int(match.group(1)))

        assert lines[0] == header
        assert rows
        assert all(row.startswith("Row ") for row in rows)
        assert len(rows) <= 15
        assert chunk.token_count <= 400
        assert chunk.section_title == f"Rows {row_numbers[0]}-{row_numbers[-1]}"
        observed_ids.extend(
            ticket_id
            for row in rows
            for ticket_id in re.findall(r"T-\d+", row)
        )

    assert Counter(observed_ids) == expected_ids
    assert all(count == 1 for count in Counter(observed_ids).values())


def test_csv_final_short_chunk_merges_only_within_row_limit(
    tmp_path: Path,
) -> None:
    """A tiny final row may merge by row count, but never past fifteen rows."""
    mergeable = tmp_path / "mergeable.csv"
    mergeable.write_text(
        'ticket_id,details\nT-1,"' + "word " * 450 + '"\nT-2,small\n',
        encoding="utf-8",
    )
    merged_chunks = chunk_records(parse_csv(mergeable), "mergeable")

    assert len(merged_chunks) == 1
    assert merged_chunks[0].section_title == "Rows 1-2"
    assert len(merged_chunks[0].content.splitlines()) == 3

    row_limited = tmp_path / "row-limited.csv"
    row_limited.write_text(
        "ticket_id\n" + "".join(f"T-{index}\n" for index in range(1, 17)),
        encoding="utf-8",
    )
    limited_chunks = chunk_records(parse_csv(row_limited), "row-limited")

    assert len(limited_chunks) == 2
    assert limited_chunks[-1].section_title == "Rows 16-16"


def test_parse_document_rejects_unsupported_extensions(tmp_path: Path) -> None:
    """Unsupported file types fail explicitly."""
    unsupported = tmp_path / "notice.doc"
    unsupported.write_text("not parsed in this phase", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported document type"):
        parse_document(unsupported)


def test_corrupt_pdf_is_reported_explicitly(tmp_path: Path) -> None:
    """A malformed PDF fails parsing instead of producing empty chunks."""
    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.7\nthis is not a valid PDF")

    with pytest.raises(Exception):
        parse_document(corrupt)


def test_inspection_command_prints_ingestion_details(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI prints a file summary and chunk metadata without database access."""
    sample = tmp_path / "inspection.txt"
    sample.write_text(
        "A short paragraph for inspecting the ingestion command.",
        encoding="utf-8",
    )

    result = inspect_ingestion([str(sample)])
    output = capsys.readouterr().out

    assert result == 0
    assert "Pages or records: 1 records" in output
    assert "Low-text flag: raised" in output
    assert "Cleaned text of first page or record:" in output
    assert "First 5 chunks:" in output
    assert "tokens=" in output


def test_scanned_sample_pdf_is_flagged(caplog: LogCaptureFixture) -> None:
    """The image-only sample PDF is flagged and produces a warning."""
    records = parse_pdf(SAMPLE_DATA / "scanned_store_notice.pdf")

    result = clean_records(records)

    assert result.flagged
    assert result.warning is not None
    assert "scanned_store_notice.pdf" in caplog.text


def test_cleaner_removes_repeated_furniture_and_fixes_wrapped_words() -> None:
    """Repeated margin lines are removed without disturbing body text."""
    records: list[ParsedRecord] = [
        {
            "text": "Trailhead Gear\nPage one has water-\nproof fabric.\nConfidential",
            "page_number": 1,
            "section": None,
            "source_file": "guide.pdf",
            "layout": [
                _pdf_line("Trailhead Gear", 0, 20),
                _pdf_line("Page one has water-\nproof fabric.", 1, 150),
                _pdf_line("Confidential", 2, 770),
            ],
        },
        {
            "text": "Trailhead Gear\nPage two has more content.\nConfidential",
            "page_number": 2,
            "section": None,
            "source_file": "guide.pdf",
            "layout": [
                _pdf_line("Trailhead Gear", 0, 20),
                _pdf_line("Page two has more content.", 1, 150),
                _pdf_line("Confidential", 2, 770),
            ],
        },
    ]

    result = clean_records(records, min_text_characters=1)

    assert not result.flagged
    assert result.records[0]["text"] == "Page one has waterproof fabric."
    assert result.records[1]["text"] == "Page two has more content."


def test_refund_policy_sample_removes_numbered_margin_lines() -> None:
    """The two-page sample loses its repeated header/footer, not policy text."""
    records = parse_pdf(SAMPLE_DATA / "refund_and_returns_policy.pdf")

    result = clean_records(records)
    cleaned_text = "\n".join(record["text"] for record in result.records)

    assert len(result.records) == 2
    assert "Page 1" not in cleaned_text
    assert "Page 2" not in cleaned_text
    assert "Trailhead Gear Co. | 100 Ridge Road, Portland, OR" not in cleaned_text
    assert "Trailhead Gear Co. - Confidential Internal Document" not in cleaned_text
    assert "within 30 days of delivery" in cleaned_text
    assert "within 5 to 7 business days" in cleaned_text


def test_single_page_warranty_sample_removes_margin_and_extracts_table() -> None:
    """Single-page margin furniture is removed while table rows stay separate."""
    records = parse_pdf(SAMPLE_DATA / "product_warranty_guide.pdf")

    result = clean_records(records)
    record = result.records[0]
    table_lines = [line for line in record["layout"] if line["is_table"]]

    assert len(records) == 1
    assert "Trailhead Gear Co. - Confidential Internal Document" not in record["text"]
    assert "Page 1" not in record["text"]
    assert "Trailhead Gear Co. | 100 Ridge Road, Portland, OR" not in record["text"]
    assert "All Trailhead tents are covered for 5 years." in record["text"]
    assert "Category" not in record["text"]
    assert len(table_lines) == 1
    assert "Category: Tents | Warranty period: 5 years" in table_lines[0]["text"]

    chunks = chunk_records(result.records, "warranty")
    table_chunks = [chunk for chunk in chunks if chunk.is_table]

    assert len(table_chunks) == 1
    assert table_chunks[0].section_title == "1. Coverage periods (table)"
    assert table_chunks[0].content.startswith(
        "The table below summarizes coverage by product category."
    )
    expected_table_rows = [
        "Category: Tents | Warranty period: 5 years",
        "Category: Sleeping bags | Warranty period: 3 years",
        "Category: Stoves | Warranty period: 2 years",
        "Category: Headlamps | Warranty period: 1 year",
        "Category: Backpacks | Warranty period: Limited lifetime",
    ]
    table_rows = [
        line
        for line in table_chunks[0].content.splitlines()
        if line.startswith("Category: ")
    ]
    assert table_rows == expected_table_rows
    assert "Category: Tents | Warranty period: 5 years" not in "\n".join(
        chunk.content for chunk in chunks if not chunk.is_table
    )
    assert not any(
        "The table below summarizes coverage by product category." in chunk.content
        for chunk in chunks
        if not chunk.is_table
    )
    assert all(chunk.section_title != "5 years" for chunk in chunks)


def test_pdf_parser_suppresses_layout_recommendation(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The PDF table parser disables PyMuPDF's installation recommendation."""
    import pymupdf

    if not hasattr(pymupdf, "_recommend_layout"):
        pytest.skip("This PyMuPDF version does not emit the layout recommendation")
    monkeypatch.setattr(pymupdf, "_recommend_layout", True)

    parse_pdf(SAMPLE_DATA / "product_warranty_guide.pdf")

    output = capsys.readouterr()
    assert "Consider using the pymupdf_layout package" not in output.out
    assert "Consider using the pymupdf_layout package" not in output.err


def test_cleaner_keeps_repeated_body_table_rows() -> None:
    """Repeated table content is preserved when it is outside page margins."""
    table_row = "TNT-001 | Ridge 2 Tent | $219.00"
    records: list[ParsedRecord] = []
    for page_number in (1, 2):
        page_label = f"Page {page_number}"
        layout = [
            _pdf_line("Trailhead Gear Co.", 0, 20),
            _pdf_line(table_row, 1, 300),
            _pdf_line(page_label, 2, 770),
        ]
        records.append(
            {
                "text": f"Trailhead Gear Co.\n{table_row}\n{page_label}",
                "page_number": page_number,
                "section": None,
                "source_file": "catalog.pdf",
                "layout": layout,
            }
        )

    result = clean_records(records, min_text_characters=1)

    assert all(table_row in record["text"] for record in result.records)
    assert all("Trailhead Gear Co." not in record["text"] for record in result.records)
    assert all("Page " not in record["text"] for record in result.records)


def test_cleaner_uses_the_sixty_percent_margin_threshold() -> None:
    """A margin line on three of five pages meets the repeat threshold."""
    records: list[ParsedRecord] = []
    for page_number in range(1, 6):
        layout = [_pdf_line(f"Body content on page {page_number}", 1, 300)]
        if page_number <= 3:
            layout.insert(0, _pdf_line("Internal use only", 0, 20))
        records.append(
            {
                "text": "\n".join(line["text"] for line in layout),
                "page_number": page_number,
                "section": None,
                "source_file": "five-pages.pdf",
                "layout": layout,
            }
        )

    result = clean_records(records, min_text_characters=1)

    assert all("Internal use only" not in record["text"] for record in result.records)
    assert all("Body content" in record["text"] for record in result.records)


def test_refund_policy_sample_chunks_have_detected_sections() -> None:
    """PDF numbered and styled headings become chunk section metadata."""
    records = clean_records(
        parse_pdf(SAMPLE_DATA / "refund_and_returns_policy.pdf")
    ).records

    chunks = chunk_records(records, "refund-policy", max_tokens=80)
    section_titles = {chunk.section_title for chunk in chunks}

    assert chunks
    assert all(chunk.section_title is not None for chunk in chunks)
    assert "1. Return window" in section_titles
    assert "2. Refund timing and method" in section_titles
    assert (
        "4. Exchanges; 5. High-value returns; 6. How to start a return"
        in section_titles
    )
    assert any("Refund and Returns Policy" in chunk.content for chunk in chunks)
    assert any(
        chunk.section_title == "2. Refund timing and method"
        and "within 5 to 7 business days" in chunk.content
        for chunk in chunks
    )


@pytest.mark.parametrize(
    "filename",
    ["employee_handbook.pdf", "shipping_and_delivery_policy.pdf"],
)
def test_pdf_chunks_retain_every_numbered_heading_in_section_titles(
    filename: str,
) -> None:
    """Short same-page sections keep all included headings in chunk metadata."""
    records = clean_records(parse_pdf(SAMPLE_DATA / filename)).records
    chunks = chunk_records(records, filename)
    headings = {
        line.strip()
        for record in records
        for line in record["text"].splitlines()
        if re.match(r"^\d+(?:\.\d+)*[.)]?\s+\S", line.strip())
    }
    section_titles = {
        title
        for chunk in chunks
        for title in (chunk.section_title or "").split("; ")
    }

    assert headings
    assert headings <= section_titles
    assert all(
        any(heading in chunk.content for chunk in chunks)
        for heading in headings
    )


def test_short_section_is_not_merged_past_eight_hundred_tokens() -> None:
    """A same-page short section stays separate if the combined chunk is too large."""
    small_content = "small " * 30
    small_tokens = len(_ENCODING.encode(small_content))
    first_content: str | None = None
    for count in range(750, 800):
        candidate = "policy " * count
        if (
            len(_ENCODING.encode(candidate)) < 800
            and len(_ENCODING.encode(f"{candidate}\n\n{small_content}")) >= 800
        ):
            first_content = candidate
            break

    assert first_content is not None
    chunks = [
        Chunk(
            document_id="policy",
            page_number=1,
            section_title="1. Main policy",
            chunk_index=0,
            content=first_content,
            token_count=len(_ENCODING.encode(first_content)),
        ),
        Chunk(
            document_id="policy",
            page_number=1,
            section_title="2. Short section",
            chunk_index=1,
            content=small_content,
            token_count=small_tokens,
        ),
    ]

    result = _merge_small_chunks(chunks)

    assert len(result) == 2
    assert result[1].section_title == "2. Short section"


def test_meeting_sample_keeps_headings_with_lists() -> None:
    """Meeting sections and their numbered or bulleted content remain together."""
    records = clean_records(
        parse_txt(SAMPLE_DATA / "meeting_2026-03-04_product_planning.txt")
    ).records

    chunks = chunk_records(records, "planning")
    by_section: dict[str | None, list[str]] = {}
    for chunk in chunks:
        by_section.setdefault(chunk.section_title, []).append(chunk.content)

    assert {"Summary", "Decisions", "Action items"} <= set(by_section)
    assert len(by_section["Decisions"]) == 1
    decisions = by_section["Decisions"][0]
    assert decisions.count("launch date is June 15, 2026") == 1
    assert "Marketing budget" in decisions
    assert "H3 headlamp moves to Q4 2026" in decisions
    assert "- Daniel to finalize" in by_section["Action items"][0]


def test_faq_sample_keeps_each_question_with_its_answer() -> None:
    """Each FAQ question and answer is one question-labeled chunk."""
    records = clean_records(parse_txt(SAMPLE_DATA / "faq_customer_support.txt")).records

    chunks = chunk_records(records, "faq")
    by_section = {chunk.section_title: chunk.content for chunk in chunks}

    assert len(chunks) == 6
    assert "Track Order page" in by_section["How do I track my order?"]
    assert "within 2 hours" in by_section["Can I change my shipping address?"]
    assert "Monday to Friday" in by_section["When is phone support available?"]
    assert "never expire" in by_section["Do gift cards expire?"]
    assert "authorized retailer" in by_section["Do you price match?"]
    assert "support@trailheadgear.example" in by_section["How do I contact support?"]


def test_chunker_detects_numbered_headings_without_pdf_styles() -> None:
    """Numbered headings also work for unstyled text parser records."""
    record: ParsedRecord = {
        "text": (
            "1. Return window\n\n"
            "Items may be returned within 30 days.\n\n"
            "2. Refund timing\n\n"
            "Refunds are issued within 5 business days."
        ),
        "page_number": None,
        "section": None,
        "source_file": "policy.txt",
        "layout": [],
    }

    chunks = chunk_records([record], "policy", max_tokens=40)

    assert {chunk.section_title for chunk in chunks} == {
        "1. Return window",
        "2. Refund timing",
    }


def test_cleaner_flags_empty_extraction() -> None:
    """Empty extracted text is surfaced as a flagged result."""
    records: list[ParsedRecord] = [
        {
            "text": "",
            "page_number": None,
            "section": None,
            "source_file": "empty.txt",
            "layout": [],
        }
    ]

    result = clean_records(records)

    assert result.flagged
    assert result.warning is not None


def test_chunker_keeps_metadata_and_token_overlap() -> None:
    """Short same-page chunks merge while document metadata remains intact."""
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
            "layout": [],
        }
    ]

    chunks = chunk_records(records, document_id, max_tokens=50, overlap_ratio=0.12)

    assert len(chunks) > 1
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.document_id == document_id for chunk in chunks)
    assert all(chunk.page_number == 4 for chunk in chunks)
    assert all(chunk.section_title == "Warranty" for chunk in chunks)
    assert all(chunk.token_count >= 40 for chunk in chunks)
    assert all(chunk.content for chunk in chunks)


def test_chunker_splits_a_single_oversized_paragraph() -> None:
    """A long paragraph is split into bounded overlapping chunks."""
    record: ParsedRecord = {
        "text": " ".join(f"word{index}" for index in range(220)),
        "page_number": 1,
        "section": "Long section",
        "source_file": "long.txt",
        "layout": [],
    }

    chunks = chunk_records([record], "doc-1", max_tokens=40, overlap_ratio=0.1)

    assert len(chunks) > 1
    assert all(chunk.token_count >= 40 for chunk in chunks)
    assert chunks[0].content != chunks[1].content
    first_words = chunks[0].content.split()
    second_words = chunks[1].content.split()
    assert any(first_words[-size:] == second_words[:size] for size in range(1, 6))


def test_chunker_merges_short_chunks_within_the_same_section() -> None:
    """A short initial paragraph is merged into a neighboring same-section chunk."""
    record: ParsedRecord = {
        "text": "Short note.\n\n" + " ".join(f"detail{index}" for index in range(180)),
        "page_number": 3,
        "section": "Warranty",
        "source_file": "guide.pdf",
        "layout": [],
    }

    chunks = chunk_records([record], "doc-1", max_tokens=50)

    assert len(chunks) > 1
    assert all(chunk.token_count >= 40 for chunk in chunks)
    assert any("Short note." in chunk.content for chunk in chunks)


def test_chunker_validates_options() -> None:
    """Invalid chunk sizing options fail rather than producing malformed output."""
    record: ParsedRecord = {
        "text": "one paragraph",
        "page_number": None,
        "section": None,
        "source_file": "one.txt",
        "layout": [],
    }

    with pytest.raises(ValueError, match="max_tokens"):
        chunk_records([record], "doc-1", max_tokens=0)
    with pytest.raises(ValueError, match="overlap_ratio"):
        chunk_records([record], "doc-1", overlap_ratio=1.0)


def test_eval_evidence_phrases_are_present_in_source_chunks() -> None:
    """Every answerable evaluation evidence phrase survives source chunking."""
    questions_path = EVAL_DIR / "questions.jsonl"
    questions = [
        json.loads(line)
        for line in questions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    chunks_by_source: dict[str, list[str]] = {}

    for question in questions:
        if not question["answerable"]:
            continue
        source_doc = question["source_doc"]
        if source_doc not in chunks_by_source:
            records = clean_records(
                parse_document(SAMPLE_DATA / source_doc)
            ).records
            chunks_by_source[source_doc] = [
                " ".join(chunk.content.split())
                for chunk in chunk_records(records, source_doc)
            ]
        evidence = " ".join(question["evidence_contains"].split())
        assert any(
            evidence in chunk for chunk in chunks_by_source[source_doc]
        ), f"{question['id']} evidence missing from chunks for {source_doc}"
