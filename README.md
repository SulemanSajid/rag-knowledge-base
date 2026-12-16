# Production RAG Knowledge Base

A FastAPI and Next.js application for asking grounded questions about uploaded documents,
with source citations and an explicit refusal when evidence is insufficient.

## Status

Repository skeleton. Ingestion, retrieval, and the frontend are not implemented yet.

## Quick Start

```bash
cp .env.example .env
# Edit .env and replace placeholder values.
docker compose up --build
```

The API will be available at `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`. The database health check is available at
`http://localhost:8000/health`.

See `docs/PROJECT_GUIDE.md` for the complete project specification.
