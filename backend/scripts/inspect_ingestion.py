"""Inspect parsing, cleaning, and chunking output for a supported document."""

import argparse
from collections.abc import Sequence
from pathlib import Path

from app.ingestion.chunker import chunk_records
from app.ingestion.cleaner import clean_records
from app.ingestion.parsers import parse_document


def main(argv: Sequence[str] | None = None) -> int:
    """Parse and display ingestion diagnostics for one document."""
    parser = argparse.ArgumentParser(
        description="Inspect parsed text, cleanup results, and generated chunks."
    )
    parser.add_argument(
        "file",
        type=Path,
        help="PDF, DOCX, TXT, CSV, or EML file to inspect",
    )
    args = parser.parse_args(argv)
    if not args.file.is_file():
        parser.error(f"File does not exist: {args.file}")

    try:
        records = parse_document(args.file)
    except ValueError as exc:
        parser.error(str(exc))

    cleaned = clean_records(records, source_file=args.file.name)
    chunks = chunk_records(cleaned.records, document_id=args.file.name)
    page_count = sum(record["page_number"] is not None for record in records)
    if page_count:
        page_label = "page" if page_count == 1 else "pages"
        print(f"Pages or records: {page_count} {page_label}")
    else:
        print(f"Pages or records: {len(records)} records")
    print(f"Low-text flag: {'raised' if cleaned.flagged else 'not raised'}")
    print("Cleaned text of first page or record:")
    print(cleaned.records[0]["text"] or "(empty)")
    print("First 5 chunks:")
    if not chunks:
        print("(none)")
    for chunk in chunks[:5]:
        print(
            f"Chunk {chunk.chunk_index}: tokens={chunk.token_count}, "
            f"page={chunk.page_number}, section={chunk.section_title!r}"
        )
        print(chunk.content)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
