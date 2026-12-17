# Ingestion

## Supported Types

| Type | Parser |
| --- | --- |
| PDF | PyMuPDF text/layout extraction |
| DOCX | python-docx paragraphs and tables |
| TXT | plain-text parsing |
| CSV | pandas row-oriented parsing |
| EML | Python email package |

## Pipeline

1. Validate extension and 50 MB default upload limit.
2. Stream bytes to a temporary file and calculate SHA-256.
3. Return an existing document for a duplicate content hash.
4. Create a `processing` database record.
5. Parse and clean text.
6. Reject files with fewer than 100 extracted characters.
7. Split by section and paragraph into chunks, preserving page and section metadata.
8. Batch embed chunk text.
9. Store chunks and mark the document `ready`, or mark it `failed`.

## Chunking

The chunker targets approximately 500 to 800 tokens, merges small blocks, and
preserves section titles and page numbers. CSV rows are grouped to avoid
splitting tabular records. Chunk tuning remains an isolated follow-up experiment.

## Parser Limitations

- Scanned PDFs are not OCR-processed and are rejected when text is too low.
- Complex tables and multi-column layouts may lose structure.
- EML support covers `.eml`; `.mbox` is listed in the project guide but is not
  currently implemented.
