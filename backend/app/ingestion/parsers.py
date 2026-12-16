"""Document parser functions."""

import csv
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
from typing import TypedDict

import fitz

from app.logging import log_stage_latency


class ParsedRecord(TypedDict):
    """Common extracted-text structure returned by each parser."""

    text: str
    page_number: int | None
    section: str | None
    source_file: str


def _record(
    text: str,
    source_file: str,
    page_number: int | None = None,
    section: str | None = None,
) -> ParsedRecord:
    """Create one parser result with the shared metadata shape."""
    return {
        "text": text,
        "page_number": page_number,
        "section": section,
        "source_file": source_file,
    }


@log_stage_latency
def parse_pdf(path: str | Path) -> list[ParsedRecord]:
    """Extract one text record per PDF page without attempting OCR."""
    source = Path(path)
    with fitz.open(source) as document:
        return [
            _record(page.get_text("text"), source.name, page_number=index + 1)
            for index, page in enumerate(document)
        ] or [_record("", source.name)]


@log_stage_latency
def parse_txt(path: str | Path) -> list[ParsedRecord]:
    """Read a UTF-8 text file into one common parser record."""
    source = Path(path)
    return [_record(source.read_text(encoding="utf-8-sig"), source.name)]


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
            f"{headers[index]}: {value.strip()}"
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
