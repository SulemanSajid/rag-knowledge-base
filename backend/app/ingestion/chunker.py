"""Document sectioning and paragraph-aware chunk creation."""

from dataclasses import dataclass, field
import re
from statistics import median
from typing import Sequence
from uuid import UUID

import tiktoken

from app.logging import log_stage_latency
from app.ingestion.parsers import ParsedRecord, TextLineMetadata

_ENCODING = tiktoken.get_encoding("cl100k_base")
_PARAGRAPH_SEPARATOR = _ENCODING.encode("\n\n")
_CSV_ROW_LIMIT = 15
_CSV_TOKEN_LIMIT = 400
_MINIMUM_CHUNK_TOKENS = 40
_MAX_MERGED_TOKENS = 800
_NUMBERED_HEADING = re.compile(
    r"^\s*(?:\d+[.)]|\d+(?:\.\d+)+)\s+(.+?)\s*$"
)
_UNIT_VALUE = re.compile(
    r"^\s*\d+(?:\.\d+)?\s+"
    r"(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|"
    r"business\s+days?|kg|g|km|cm|mm|lbs?|oz)\b",
    re.IGNORECASE,
)
_ENDING_PUNCTUATION = re.compile(r"[.!?;:,][\"'’”)\]]*\s*$")


@dataclass(frozen=True)
class Chunk:
    """Text chunk with the document and location metadata required for storage."""

    document_id: UUID | str
    page_number: int | None
    section_title: str | None
    chunk_index: int
    content: str
    token_count: int
    is_table: bool = False


@dataclass
class _SectionBlock:
    """Ordered text or table content associated with one section."""

    section_title: str | None
    headings: list[str] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    is_table: bool = False


def _decode(tokens: list[int]) -> str:
    """Decode token slices while tolerating slices through a UTF-8 character."""
    return _ENCODING.decode(tokens, errors="replace").strip()


def _word_count(text: str) -> int:
    """Count words for concise heading validation."""
    return len(re.findall(r"\b[\w]+(?:['’][\w]+)?\b", text))


def _is_numbered_heading(text: str, max_words: int) -> bool:
    """Recognize short numbered headings, not numbered prose or quantities."""
    match = _NUMBERED_HEADING.fullmatch(text.strip())
    return bool(
        match
        and not _ENDING_PUNCTUATION.search(text)
        and not _UNIT_VALUE.match(text)
        and _word_count(match.group(1)) <= max_words
    )


def _is_plain_text_heading(text: str) -> bool:
    """Recognize short, unnumbered TXT headings without list markers."""
    return (
        not text.startswith("-")
        and not _ENDING_PUNCTUATION.search(text)
        and not _UNIT_VALUE.match(text)
        and _word_count(text) <= 6
    )


def _question_has_answer(lines: Sequence[str], index: int) -> bool:
    """Check that a question line is followed by answer text, not another title."""
    for following in lines[index + 1 :]:
        answer = following.strip()
        if not answer:
            continue
        return not answer.endswith("?") and not _is_numbered_heading(answer, 8)
    return False


def _document_body_font_size(records: Sequence[ParsedRecord]) -> float | None:
    """Estimate body font size for identifying styled PDF headings."""
    sizes = [
        line["font_size"]
        for record in records
        for line in record["layout"]
        if not line["is_table"] and line["font_size"] > 0
    ]
    return median(sizes) if sizes else None


def _is_pdf_heading(line: TextLineMetadata, body_font_size: float | None) -> bool:
    """Recognize short numbered headings or visually distinct PDF lines."""
    text = line["text"].strip()
    if _UNIT_VALUE.match(text):
        return False
    if _is_numbered_heading(text, 12):
        return True
    if (
        not text
        or _ENDING_PUNCTUATION.search(text)
        or _word_count(text) > 12
    ):
        return False
    return line["bold"] or (
        body_font_size is not None
        and line["font_size"] >= body_font_size * 1.2
    )


def _extract_table_lead_in(
    blocks: list[_SectionBlock],
) -> tuple[str | None, str | None]:
    """Move the nearest preceding sentence mentioning a table into its table block."""
    for block in reversed(blocks):
        if block.is_table:
            break
        for paragraph_index in range(len(block.paragraphs) - 1, -1, -1):
            paragraph = block.paragraphs[paragraph_index]
            sentences = re.split(r"(?<=[.!?])\s+", paragraph.strip())
            for sentence_index in range(len(sentences) - 1, -1, -1):
                sentence = sentences[sentence_index].strip()
                if not re.search(r"\btable\b", sentence, re.IGNORECASE):
                    continue
                remaining = " ".join(
                    part.strip()
                    for index, part in enumerate(sentences)
                    if index != sentence_index and part.strip()
                )
                if remaining:
                    block.paragraphs[paragraph_index] = remaining
                else:
                    del block.paragraphs[paragraph_index]
                    if not block.paragraphs:
                        block.headings.clear()
                return sentence, block.section_title
    return None, None


def _record_sections(
    record: ParsedRecord,
    active_section: str | None,
    body_font_size: float | None,
) -> tuple[list[_SectionBlock], str | None]:
    """Split parsed content into ordered section and table blocks."""
    blocks: list[_SectionBlock] = []
    section = record["section"] or active_section
    paragraph_lines: list[str] = []

    def ensure_block() -> _SectionBlock:
        if (
            not blocks
            or blocks[-1].is_table
            or blocks[-1].section_title != section
        ):
            blocks.append(_SectionBlock(section_title=section))
        return blocks[-1]

    def flush_paragraph() -> None:
        if paragraph_lines:
            ensure_block().paragraphs.append("\n".join(paragraph_lines).strip())
            paragraph_lines.clear()

    def add_heading(text: str) -> None:
        nonlocal section
        flush_paragraph()
        heading = text.strip()
        if (
            _is_numbered_heading(heading, 12)
            and blocks
            and not blocks[-1].is_table
            and blocks[-1].headings
            and not blocks[-1].paragraphs
            and not _is_numbered_heading(blocks[-1].headings[-1], 12)
        ):
            previous_headings = blocks.pop().headings
            section = heading
            block = ensure_block()
            block.headings.extend(previous_headings)
            block.headings.append(heading)
            return
        section = heading
        ensure_block().headings.append(heading)

    def add_table(text: str) -> None:
        flush_paragraph()
        lead_in, lead_section = _extract_table_lead_in(blocks)
        table_section = lead_section or section
        table_title = f"{table_section} (table)" if table_section else "(table)"
        if lead_in:
            blocks.append(
                _SectionBlock(
                    section_title=table_title,
                    paragraphs=[lead_in, text],
                    is_table=True,
                )
            )
            return
        if (
            blocks
            and not blocks[-1].is_table
            and blocks[-1].headings
            and not blocks[-1].paragraphs
        ):
            heading_block = blocks.pop()
            blocks.append(
                _SectionBlock(
                    section_title=table_title,
                    headings=heading_block.headings,
                    paragraphs=[text],
                    is_table=True,
                )
            )
            return
        blocks.append(
            _SectionBlock(
                section_title=table_title,
                paragraphs=[text],
                is_table=True,
            )
        )

    if record["layout"]:
        previous_block: int | None = None
        for line in record["layout"]:
            if previous_block is not None and line["block_index"] != previous_block:
                flush_paragraph()
            if line["is_table"]:
                add_table(line["text"])
            elif _is_pdf_heading(line, body_font_size):
                add_heading(line["text"])
            else:
                paragraph_lines.append(line["text"])
            previous_block = line["block_index"]
        flush_paragraph()
    elif record["source_file"].lower().endswith(".txt"):
        lines = record["text"].splitlines()
        preceded_by_blank = True
        for index, line in enumerate(lines):
            text = line.strip()
            if not text:
                flush_paragraph()
                preceded_by_blank = True
                continue
            question_heading = text.endswith("?") and _question_has_answer(lines, index)
            if (
                question_heading
                or _is_numbered_heading(text, 8)
                or (preceded_by_blank and _is_plain_text_heading(text))
            ):
                add_heading(text)
            else:
                paragraph_lines.append(text)
            preceded_by_blank = False
        flush_paragraph()
    else:
        for paragraph in record["text"].split("\n\n"):
            if paragraph.strip():
                paragraph_lines.append(paragraph.strip())
                flush_paragraph()

    resolved_blocks: list[_SectionBlock] = []
    pending_headings: list[str] = []
    for block in blocks:
        if not block.is_table and block.headings and not block.paragraphs:
            pending_headings.extend(block.headings)
            continue
        if pending_headings:
            block.headings[:0] = pending_headings
            pending_headings.clear()
        resolved_blocks.append(block)

    return resolved_blocks, section


def _can_merge(first: Chunk, second: Chunk) -> bool:
    """Check whether small chunks share a section or a known page."""
    same_section = first.section_title == second.section_title
    same_page = (
        first.page_number is not None
        and first.page_number == second.page_number
    )
    return same_section or same_page


def _combine_chunks(first: Chunk, second: Chunk) -> Chunk:
    """Merge adjacent chunks without splitting any table content."""
    content = f"{first.content}\n\n{second.content}"
    titles = list(
        dict.fromkeys(
            title
            for chunk in (first, second)
            for title in (chunk.section_title or "").split("; ")
            if title
        )
    )
    return Chunk(
        document_id=first.document_id,
        page_number=first.page_number,
        section_title="; ".join(titles) or None,
        chunk_index=first.chunk_index,
        content=content,
        token_count=len(_ENCODING.encode(content)),
        is_table=first.is_table or second.is_table,
    )


def _merge_small_chunks(
    chunks: list[Chunk],
    minimum_tokens: int = _MINIMUM_CHUNK_TOKENS,
) -> list[Chunk]:
    """Merge short neighboring sections without exceeding the combined token cap."""
    merged = list(chunks)
    index = 0
    while index < len(merged):
        if merged[index].token_count >= minimum_tokens:
            index += 1
            continue
        for neighbor_index in (index - 1, index + 1):
            if not 0 <= neighbor_index < len(merged):
                continue
            first_index, second_index = sorted((index, neighbor_index))
            first, second = merged[first_index], merged[second_index]
            if (
                first.is_table
                or second.is_table
                or not _can_merge(first, second)
            ):
                continue
            combined = _combine_chunks(first, second)
            if combined.token_count >= _MAX_MERGED_TOKENS:
                continue
            merged[first_index] = combined
            del merged[second_index]
            index = max(0, first_index - 1)
            break
        else:
            index += 1
            continue
    return [
        Chunk(
            document_id=chunk.document_id,
            page_number=chunk.page_number,
            section_title=chunk.section_title,
            chunk_index=index,
            content=chunk.content,
            token_count=chunk.token_count,
            is_table=chunk.is_table,
        )
        for index, chunk in enumerate(merged)
    ]


def _chunk_csv_record(
    record: ParsedRecord,
    document_id: UUID | str,
    start_index: int,
) -> list[Chunk]:
    """Chunk a CSV record on complete rows with a repeated header and no overlap."""
    lines = record["text"].splitlines()
    if not lines:
        return []

    header = lines[0].strip()
    rows: list[tuple[int, str]] = []
    for line in lines[1:]:
        if not line.strip():
            continue
        match = re.match(r"^Row\s+(\d+):", line)
        if match is None:
            raise ValueError(
                f"Malformed parsed CSV row in {record['source_file']}: {line!r}"
            )
        rows.append((int(match.group(1)), line.strip()))

    groups: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []

    def content_for(group: Sequence[tuple[int, str]]) -> str:
        return "\n".join([header, *(row for _, row in group)])

    for row in rows:
        candidate = [*current, row]
        if current and (
            len(current) >= _CSV_ROW_LIMIT
            or len(_ENCODING.encode(content_for(candidate))) > _CSV_TOKEN_LIMIT
        ):
            groups.append(current)
            current = []
        current.append(row)
    if current:
        groups.append(current)

    if (
        len(groups) > 1
        and len(_ENCODING.encode(content_for(groups[-1]))) < _MINIMUM_CHUNK_TOKENS
    ):
        combined_rows = [*groups[-2], *groups[-1]]
        if len(combined_rows) <= _CSV_ROW_LIMIT:
            groups[-2:] = [combined_rows]

    return [
        Chunk(
            document_id=document_id,
            page_number=record["page_number"],
            section_title=f"Rows {group[0][0]}-{group[-1][0]}",
            chunk_index=start_index + offset,
            content=content_for(group),
            token_count=len(_ENCODING.encode(content_for(group))),
        )
        for offset, group in enumerate(groups)
    ]


@log_stage_latency
def chunk_records(
    records: Sequence[ParsedRecord],
    document_id: UUID | str,
    *,
    max_tokens: int = 700,
    overlap_ratio: float = 0.12,
) -> list[Chunk]:
    """Create section-aware chunks, preserving FAQ pairs and whole PDF tables."""
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")
    if not 0 <= overlap_ratio < 1:
        raise ValueError("overlap_ratio must be in the range [0, 1)")

    if records and all(
        record["source_file"].lower().endswith(".csv") for record in records
    ):
        csv_chunks: list[Chunk] = []
        for record in records:
            csv_chunks.extend(
                _chunk_csv_record(record, document_id, len(csv_chunks))
            )
        return csv_chunks

    overlap_tokens = min(round(max_tokens * overlap_ratio), max_tokens - 1)
    chunks: list[Chunk] = []
    body_font_size = _document_body_font_size(records)
    active_section: str | None = None

    for record in records:
        blocks, active_section = _record_sections(
            record,
            active_section,
            body_font_size,
        )
        for block in blocks:
            if block.is_table:
                content = "\n\n".join(block.headings + block.paragraphs).strip()
                if content:
                    chunks.append(
                        Chunk(
                            document_id=document_id,
                            page_number=record["page_number"],
                            section_title=block.section_title,
                            chunk_index=len(chunks),
                            content=content,
                            token_count=len(_ENCODING.encode(content)),
                            is_table=True,
                        )
                    )
                continue

            paragraphs = list(block.paragraphs)
            if block.headings and paragraphs:
                paragraphs[0] = "\n\n".join(
                    block.headings + [paragraphs[0]]
                )
            current_tokens: list[int] = []
            current_is_overlap = False

            def append_chunk(tokens: list[int]) -> None:
                content = _decode(tokens)
                if content:
                    chunks.append(
                        Chunk(
                            document_id=document_id,
                            page_number=record["page_number"],
                            section_title=block.section_title,
                            chunk_index=len(chunks),
                            content=content,
                            token_count=len(_ENCODING.encode(content)),
                        )
                    )

            for paragraph in paragraphs:
                paragraph_tokens = _ENCODING.encode(paragraph)
                if len(paragraph_tokens) > max_tokens:
                    if current_tokens and not current_is_overlap:
                        append_chunk(current_tokens)

                    current_tokens = []
                    stride = max_tokens - overlap_tokens
                    offset = 0
                    while offset < len(paragraph_tokens):
                        segment = paragraph_tokens[offset : offset + max_tokens]
                        append_chunk(segment)
                        offset += stride
                    current_tokens = (
                        paragraph_tokens[-overlap_tokens:] if overlap_tokens else []
                    )
                    current_is_overlap = bool(current_tokens)
                    continue

                separator = _PARAGRAPH_SEPARATOR if current_tokens else []
                candidate = current_tokens + separator + paragraph_tokens
                if len(candidate) <= max_tokens:
                    current_tokens = candidate
                    current_is_overlap = False
                    continue

                if current_is_overlap:
                    available_overlap = (
                        max_tokens - len(paragraph_tokens) - len(separator)
                    )
                    retained_overlap = min(overlap_tokens, max(0, available_overlap))
                    current_tokens = (
                        current_tokens[-retained_overlap:] if retained_overlap else []
                    )
                    if current_tokens:
                        current_tokens.extend(_PARAGRAPH_SEPARATOR)
                    current_tokens.extend(paragraph_tokens)
                    current_is_overlap = False
                    continue

                append_chunk(current_tokens)
                available_overlap = (
                    max_tokens - len(paragraph_tokens) - len(separator)
                )
                retained_overlap = min(overlap_tokens, max(0, available_overlap))
                current_tokens = (
                    current_tokens[-retained_overlap:] if retained_overlap else []
                )
                if current_tokens:
                    current_tokens.extend(_PARAGRAPH_SEPARATOR)
                current_tokens.extend(paragraph_tokens)
                current_is_overlap = False

            if current_tokens:
                append_chunk(current_tokens)

    return _merge_small_chunks(chunks)
