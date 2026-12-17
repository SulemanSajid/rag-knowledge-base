# Production RAG Knowledge Base

A FastAPI and Next.js application for asking grounded questions about uploaded documents,
with source citations and an explicit refusal when evidence is insufficient.

## Status

The backend supports PDF, DOCX, TXT, CSV, and EML ingestion, PostgreSQL + pgvector
storage, hybrid vector/full-text retrieval, grounded query answers, citations,
and evaluation. The Next.js frontend remains a placeholder pending Phase 6.

## Quick Start

```bash
cp .env.example .env
# Edit .env and replace placeholder values.
docker compose up --build
```

The API will be available at `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`. The database health check is available at
`http://localhost:8000/health`.

Set `OPENAI_API_KEY` only when `EMBEDDING_PROVIDER=openai`. For Ollama, set
`EMBEDDING_PROVIDER=ollama`, configure `OLLAMA_BASE_URL`, and ensure the chosen
model is available to Ollama. Embedding model, dimensions, batch size, timeout,
and maximum upload size are configurable in `.env`.

Set `ENVIRONMENT=production` and `API_KEY` to a strong secret to enforce
`X-API-Key` authentication on document and query routes. `RATE_LIMIT_PER_MINUTE`
limits high-cost POST requests, and `CORS_ORIGINS` restricts browser origins.
Upload a file with:

```bash
curl -F "file=@sample_data/refund_and_returns_policy.pdf" \
  http://localhost:8000/documents
```

Documents can be listed at `GET /documents` and removed at
`DELETE /documents/{id}`.

## Inspect Ingestion

From the `backend` directory, inspect parsing, cleanup, and chunking for a supported file:

```powershell
python -m scripts.inspect_ingestion ..\sample_data\scanned_store_notice.pdf
```

See `docs/PROJECT_GUIDE.md` for the complete project specification.
