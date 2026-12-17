# Production RAG Knowledge Base

A FastAPI and Next.js application for asking grounded questions about uploaded documents,
with source citations and an explicit refusal when evidence is insufficient.

## Status

Phase 1 ingestion supports PDF, DOCX, TXT, CSV, and EML uploads with PostgreSQL
storage and OpenAI embeddings. Retrieval and the frontend are not implemented yet.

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
