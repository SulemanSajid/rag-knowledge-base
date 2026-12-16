"""Document chunking functions."""

from dataclasses import dataclass
from typing import Sequence
from uuid import UUID

import tiktoken

from app.logging import log_stage_latency
from app.ingestion.parsers import ParsedRecord

_ENCODING = tiktoken.get_encoding("cl100k_base")
_PARAGRAPH_SEPARATOR = _ENCODING.encode("\n\n")


@dataclass(frozen=True)
class Chunk:
    """Text chunk with the document and location metadata required for storage."""

    document_id: UUID | str
    page_number: int | None
    section_title: str | None
    chunk_index: int
    content: str
    token_count: int


def _decode(tokens: list[int]) -> str:
    """Decode token slices while tolerating slices through a UTF-8 character."""
    return _ENCODING.decode(tokens, errors="replace").strip()


@log_stage_latency
def chunk_records(
    records: Sequence[ParsedRecord],
    document_id: UUID | str,
    *,
    max_tokens: int = 700,
    overlap_ratio: float = 0.12,
) -> list[Chunk]:
    """Create paragraph-aware token chunks while retaining page and section data."""
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")
    if not 0 <= overlap_ratio < 1:
        raise ValueError("overlap_ratio must be in the range [0, 1)")

    overlap_tokens = min(round(max_tokens * overlap_ratio), max_tokens - 1)
    chunks: list[Chunk] = []

    for record in records:
        paragraphs = [
            paragraph.strip()
            for paragraph in record["text"].split("\n\n")
            if paragraph.strip()
        ]
        current_tokens: list[int] = []
        current_is_overlap = False

        def append_chunk(tokens: list[int]) -> None:
            content = _decode(tokens)
            if content:
                chunks.append(
                    Chunk(
                        document_id=document_id,
                        page_number=record["page_number"],
                        section_title=record["section"],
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
                current_tokens = paragraph_tokens[-overlap_tokens:] if overlap_tokens else []
                current_is_overlap = bool(current_tokens)
                continue

            separator = _PARAGRAPH_SEPARATOR if current_tokens else []
            candidate = current_tokens + separator + paragraph_tokens
            if len(candidate) <= max_tokens:
                current_tokens = candidate
                current_is_overlap = False
                continue

            if current_is_overlap:
                available_overlap = max_tokens - len(paragraph_tokens) - len(separator)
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
            available_overlap = max_tokens - len(paragraph_tokens) - len(separator)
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

    return chunks
