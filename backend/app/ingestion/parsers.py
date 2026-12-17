"""Document parser functions."""

import csv
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
from typing import Any, TypedDict

from docx import Document
import pymupdf

from app.logging import log_stage_latency


class TextLineMetadata(TypedDict):
    """PDF text or table block location and style used during ingestion."""

    text: str
    block_index: int
    y0: float
    y1: float
    page_height: float
    font_size: float
    bold: bool
    is_table: bool


class ParsedRecord(TypedDict):
    """Common extracted-text structure returned by each parser."""

    text: str
    page_number: int | None
    section: str | None
    source_file: str
    layout: list[TextLineMetadata]


def _record(
    text: str,
    source_file: str,
    page_number: int | None = None,
    section: str | None = None,
    layout: list[TextLineMetadata] | None = None,
) -> ParsedRecord:
    """Create one parser result with the shared metadata shape."""
    return {
        "text": text,
        "page_number": page_number,
        "section": section,
        "source_file": source_file,
        "layout": layout or [],
    }


@log_stage_latency
def parse_pdf(path: str | Path) -> list[ParsedRecord]:
    """Extract one text record per PDF page without attempting OCR."""
    source = Path(path)
    if hasattr(pymupdf, "no_recommend_layout"):
        pymupdf.no_recommend_layout()
    with pymupdf.open(source) as document:
        records: list[ParsedRecord] = []
        for page_number, page in enumerate(document, start=1):
            page_data = page.get_text("dict", sort=True)
            page_elements: list[
                tuple[float, float, bool, list[dict[str, Any]], str, float]
            ] = []
            table_boxes: list[tuple[float, float, float, float]] = []

            for table in page.find_tables().tables:
                table_boxes.append(table.bbox)
                extracted_rows = table.extract()
                if not extracted_rows:
                    continue
                header_names = table.header.names
                if not header_names:
                    header_names = extracted_rows[0]
                    data_rows = extracted_rows[1:]
                elif not table.header.external and [
                    str(value or "").strip().casefold() for value in extracted_rows[0]
                ] == [str(value or "").strip().casefold() for value in header_names]:
                    data_rows = extracted_rows[1:]
                else:
                    data_rows = extracted_rows

                headers = [
                    str(name).strip() if name else f"Column {index + 1}"
                    for index, name in enumerate(header_names)
                ]
                rendered_rows: list[str] = []
                nonempty_cell_count = 0
                for row in data_rows:
                    values = [
                        f"{headers[index]}: {str(value).strip()}"
                        for index, value in enumerate(row)
                        if index < len(headers) and value is not None and str(value).strip()
                    ]
                    if values:
                        rendered_rows.append(" | ".join(values))
                        nonempty_cell_count += len(values)
                if nonempty_cell_count < 2:
                    continue

                x0, y0, _, y1 = table.bbox
                page_elements.append(
                    (
                        y0,
                        x0,
                        True,
                        [],
                        "\n".join(rendered_rows),
                        y1,
                    )
                )

            for block in page_data["blocks"]:
                if "lines" not in block:
                    continue
                block_lines = [
                    line
                    for line in block["lines"]
                    if not any(
                        line["bbox"][0] < box[2]
                        and line["bbox"][2] > box[0]
                        and line["bbox"][1] < box[3]
                        and line["bbox"][3] > box[1]
                        for box in table_boxes
                    )
                ]
                if not block_lines:
                    continue
                page_elements.append(
                    (
                        min(line["bbox"][1] for line in block_lines),
                        min(line["bbox"][0] for line in block_lines),
                        False,
                        block_lines,
                        "",
                        max(line["bbox"][3] for line in block_lines),
                    )
                )

            page_elements.sort(key=lambda element: (element[0], element[1]))
            layout: list[TextLineMetadata] = []
            text_blocks: list[str] = []
            for block_index, element in enumerate(page_elements):
                y0, _, is_table, block_lines, table_text, y1 = element
                if is_table:
                    layout.append(
                        {
                            "text": table_text,
                            "block_index": block_index,
                            "y0": y0,
                            "y1": y1,
                            "page_height": page.rect.height,
                            "font_size": 0.0,
                            "bold": False,
                            "is_table": True,
                        }
                    )
                    continue
                block_lines: list[str] = []
                for line in element[3]:
                    spans = line["spans"]
                    line_text = "".join(span["text"] for span in spans).strip()
                    if not line_text:
                        continue
                    layout.append(
                        {
                            "text": line_text,
                            "block_index": block_index,
                            "y0": line["bbox"][1],
                            "y1": line["bbox"][3],
                            "page_height": page.rect.height,
                            "font_size": max(span["size"] for span in spans),
                            "bold": any(
                                span["flags"] & pymupdf.TEXT_FONT_BOLD
                                for span in spans
                            ),
                            "is_table": False,
                        }
                    )
                    block_lines.append(line_text)
                if block_lines:
                    text_blocks.append("\n".join(block_lines))
            records.append(
                _record(
                    "\n\n".join(text_blocks),
                    source.name,
                    page_number=page_number,
                    layout=layout,
                )
            )
        return records or [_record("", source.name)]


@log_stage_latency
def parse_txt(path: str | Path) -> list[ParsedRecord]:
    """Read a UTF-8 text file into one common parser record."""
    source = Path(path)
    return [_record(source.read_text(encoding="utf-8-sig"), source.name)]


@log_stage_latency
def parse_docx(path: str | Path) -> list[ParsedRecord]:
    """Extract DOCX paragraphs grouped by their nearest styled heading."""
    source = Path(path)
    document = Document(source)
    records: list[ParsedRecord] = []
    section: str | None = None
    paragraphs: list[str] = []

    def flush_section() -> None:
        if paragraphs:
            records.append(
                _record(
                    "\n\n".join(paragraphs),
                    source.name,
                    section=section,
                )
            )
            paragraphs.clear()

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style_name = paragraph.style.name if paragraph.style else ""
        if style_name.casefold().startswith("heading"):
            flush_section()
            section = text
        paragraphs.append(text)

    flush_section()
    return records or [_record("", source.name)]


@log_stage_latency
def parse_csv(path: str | Path) -> list[ParsedRecord]:
    """Convert CSV headers and rows into a readable text record."""
    source = Path(path)
    with source.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))

    if not rows:
        return [_record("", source.name)]

    headers = [header.strip() or f"column_{index + 1}" for index, header in enumerate(rows[0])]
    lines = [", ".join(headers)]
    for row_number, row in enumerate(rows[1:], start=1):
        values = [
            f"{headers[index]}: {' '.join(value.split())}"
            for index, value in enumerate(row)
            if index < len(headers) and value.strip()
        ]
        if values:
            lines.append(f"Row {row_number}: " + "; ".join(values))

    return [_record("\n".join(lines), source.name)]


@log_stage_latency
def parse_eml(path: str | Path) -> list[ParsedRecord]:
    """Extract message headers and plain-text body from an EML file."""
    source = Path(path)
    with source.open("rb") as file:
        message = BytesParser(policy=policy.default).parse(file)

    subject = str(message.get("subject", "")).strip()
    body_parts: list[str] = []
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.get_content_type() != "text/plain":
            continue
        if part.get_content_disposition() == "attachment":
            continue
        content = part.get_content()
        if isinstance(content, str) and content.strip():
            body_parts.append(content.strip())

    headers = [
        f"{name}: {str(message.get(name, '')).strip()}"
        for name in ("from", "to", "date")
        if message.get(name)
    ]
    if subject:
        headers.insert(0, f"Subject: {subject}")
    text = "\n".join(headers + ([""] if headers and body_parts else []) + body_parts)
    return [_record(text, source.name, section=subject or None)]


def parse_document(path: str | Path) -> list[ParsedRecord]:
    """Select a supported parser using the input file extension."""
    source = Path(path)
    parsers = {
        ".pdf": parse_pdf,
        ".docx": parse_docx,
        ".txt": parse_txt,
        ".csv": parse_csv,
        ".eml": parse_eml,
    }
    try:
        parser = parsers[source.suffix.lower()]
    except KeyError as exc:
        raise ValueError(f"Unsupported document type: {source.suffix}") from exc
    return parser(source)


def normalize_extracted_text(text: str) -> str:
    """Normalize line wrapping, dehyphenation, and whitespace in extracted text."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?<=[A-Za-z])-[ \t]*\n[ \t]*(?=[a-z])", "", text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text)
    return text.strip()
