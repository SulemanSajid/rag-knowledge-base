# Limitations

- The evaluation has 46 questions and a fictional 12-document corpus.
- The reranker named in the project guide is not implemented.
- Chunk tuning, metadata filters, and refusal-threshold tuning are incomplete.
- No OCR is performed for image-only or scanned PDFs.
- PDF tables and complex layouts may lose structure.
- `.mbox` ingestion is not implemented.
- The Next.js frontend is only a placeholder.
- Authentication uses a single shared API key, with no users or document isolation.
- Rate limiting is process-local and not suitable across multiple replicas.
- The Ollama deployment has no hosted-provider cost estimate.
- Public deployment and a real demo URL have not been completed.
