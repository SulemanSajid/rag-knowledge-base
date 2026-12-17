# Changelog

## v0.4 - Production hardening and documentation

- Added API-key authentication, CORS controls, rate limiting, and CI.
- Added database migration checks for embedding model/dimension changes.
- Added the metrics endpoint and expanded API examples.
- Added grounded-answer validation and 46-question category coverage.
- Added the documentation, runbook, security, limitations, and interview set.
- Reranking and public deployment remain unfinished.

## v0.3 - Hybrid retrieval

- Added PostgreSQL full-text search.
- Added reciprocal-rank fusion over vector and keyword results.
- Added production authentication and rate limiting.
- Measured 46-question hybrid evaluation:
  hit rate `100.0%`, MRR `98.2%`, groundedness `73.7%`,
  exact answer match `71.7%`, refusal accuracy `97.8%`.

## v0.2 - Evaluation and grounded answering

- Added the 46-question evaluation harness.
- Added citation validation and refusal normalization.
- Published baseline and top-k comparison results.

## v0.1 - Ingestion and vector baseline

- Added PDF, DOCX, TXT, CSV, and EML ingestion.
- Added PostgreSQL chunk storage and pgvector embeddings.
- Added `/documents`, `/query`, `/health`, query logging, and Docker Compose.
