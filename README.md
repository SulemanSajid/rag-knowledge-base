# Production RAG Knowledge Base

A FastAPI knowledge-base application that ingests PDFs, DOCX, CSV, text, and email
exports, combines vector and PostgreSQL full-text search, and answers questions
with numbered source citations or an explicit refusal.

**Status:** Personal project; backend runs locally in Docker. Public deployment
and the Next.js UI are not complete.

## Features

- PDF, DOCX, TXT, CSV, and EML ingestion
- Content-hash duplicate detection and transactional chunk storage
- pgvector cosine search plus PostgreSQL full-text search with RRF fusion
- Citation validation and canonical refusal handling
- Per-query timing, token usage, cost, and error logging
- API-key authentication, rate limiting, CORS controls, and upload limits
- 46-question evaluation set and reproducible metrics

## Architecture

```mermaid
flowchart LR
  User[API client] --> API[FastAPI]
  API --> Embed[Embedding provider]
  API --> Hybrid[Vector + PostgreSQL FTS]
  Hybrid --> Fuse[RRF]
  Fuse --> Prompt[Grounded prompt]
  Prompt --> LLM[Ollama / hosted provider]
  API --> PG[(PostgreSQL + pgvector)]
  Upload[Document upload] --> Parse[Parse / clean / chunk]
  Parse --> Embed
  Embed --> PG
```

## Tech Stack

| Layer | Choice |
| --- | --- |
| API | Python, FastAPI |
| Database | PostgreSQL 16, pgvector |
| Search | pgvector cosine search, PostgreSQL FTS, RRF |
| Embeddings | OpenAI or Ollama |
| Generation | Ollama, with retry and timeout handling |
| Evaluation | Python / pytest |
| Deployment | Docker Compose |

## Evaluation Results

Measured against all 46 committed questions across 12 ready sample documents.

| Experiment | k | Hit rate | MRR | Groundedness | Answer match | Refusal accuracy | p95 total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vector-only baseline | 8 | 100.0% | 98.2% | 26.3% | 37.0% | 69.6% | 6.303 s |
| Hybrid vector + FTS with RRF | 8 | 100.0% | 98.2% | 73.7% | 71.7% | 97.8% | 6.954 s |

The hybrid change improved groundedness and refusal behavior without changing
retrieval hit rate or MRR. It increased p95 total latency. Full details are in
[docs/evaluation.md](docs/evaluation.md).

## Quick Start

```powershell
Copy-Item .env.example .env
docker compose up --build -d
start http://localhost:3000
curl.exe http://localhost:8000/health
curl.exe -F "file=@sample_data/refund_and_returns_policy.pdf" http://localhost:8000/documents
curl.exe -X POST http://localhost:8000/query -H "Content-Type: application/json" -d '{"question":"How long is the return period?","top_k":8}'
```

API documentation is available at `http://localhost:8000/docs`.

For Ollama, set `EMBEDDING_PROVIDER=ollama`,
`EMBEDDING_MODEL=nomic-embed-text`, and `EMBEDDING_DIMENSIONS=768`. Pull the
models used by `EMBEDDING_MODEL` and `LLM_MODEL` before starting the backend.

## Test and Evaluate

```powershell
& ".\.venv\Scripts\python.exe" -m pytest -q
docker compose exec backend python /eval/run_eval.py --config-name hybrid-rrf-v1
```

The evaluation report is written to `eval/results/`.

## Configuration

See [.env.example](.env.example). Important values include database credentials,
embedding and LLM providers, retrieval candidates/top-k, upload limits, CORS
origins, API-key authentication, and request limits.

Set `ENVIRONMENT=production` and a non-empty `API_KEY` to require
`X-API-Key` on document and query routes.

## Documentation

- [Architecture](docs/architecture.md)
- [Frontend implementation guide](docs/frontend.md)
- [API](docs/api.md)
- [Data model](docs/data-model.md)
- [Ingestion](docs/ingestion.md)
- [Retrieval](docs/retrieval.md)
- [Prompts](docs/prompts.md)
- [Evaluation](docs/evaluation.md)
- [Cost and latency](docs/cost-and-latency.md)
- [Runbook](docs/runbook.md)
- [Security](docs/security.md)
- [Limitations](docs/limitations.md)
- [Interview notes](docs/interview.md)
- [Resume and interview material](docs/resume.md)
- [Demo asset plan](docs/demo-assets.md)
- [Definition-of-done status](docs/definition-of-done.md)

## Known Limitations

The reranker is not yet implemented. The evaluation
uses a small fictional corpus, and scanned-PDF/OCR support is limited.

## Non-goals

- Fine-tuning
- Multi-agent behavior
- Enterprise multi-tenancy
- Complex UI polish

## Definition of Done Status

- [ ] Public URL works and a sample dataset is preloaded
- [x] Upload, query, citations, and refusal behavior work locally
- [ ] Reranking implemented and compared with baseline
- [x] 46-question reproducible evaluation set
- [ ] Latency/cost improvement measured and implemented
- [x] Retries, timeouts, and provider error handling
- [x] Authentication and rate limiting
- [x] Structured logs and health endpoint
- [x] Tests passing locally and in CI
- [x] Docker Compose setup
- [ ] Demo video and deployed public URL
