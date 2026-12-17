# API

Interactive OpenAPI documentation is served at `/docs`.

## Authentication

Document and query routes accept `X-API-Key` when `API_KEY` is configured.
In development `API_KEY` may remain empty. In production the application refuses
to start unless `API_KEY` is set.

## POST /documents

Upload and ingest a PDF, DOCX, TXT, CSV, or EML file.

```powershell
curl.exe -F "file=@sample_data/refund_and_returns_policy.pdf" http://localhost:8000/documents
```

With authentication:

```powershell
curl.exe -F "file=@sample_data/refund_and_returns_policy.pdf" -H "X-API-Key: $env:API_KEY" http://localhost:8000/documents
```

Success returns `201`; an identical content hash returns `200` with the existing
document response.

## GET /documents

List documents and chunk counts.

```powershell
curl.exe http://localhost:8000/documents
```

## DELETE /documents/{id}

Delete a document and its chunks through the database cascade.

```powershell
curl.exe -X DELETE http://localhost:8000/documents/<document-id>
```

## POST /query

Ask a question and return a grounded answer, citations, refusal status, citation
validation, and stage timings.

```powershell
curl.exe -X POST http://localhost:8000/query -H "Content-Type: application/json" -d '{\"question\":\"How long is the return period?\",\"top_k\":8}'
```

## GET /health

Report API and database readiness. Database failure returns HTTP `503`.

```powershell
curl.exe http://localhost:8000/health
```

## GET /metrics

Return basic document and query counters.

```powershell
curl.exe http://localhost:8000/metrics
```

Example response:

```json
{
  "documents_total": 12,
  "documents_ready": 11,
  "documents_failed": 1,
  "queries_total": 46,
  "queries_refused": 8
}
```

## Error Responses

The API uses FastAPI JSON error bodies. Common statuses include `400` for invalid
input, `401` for authentication failure, `413` for oversized uploads, `415` for
unsupported file types, `422` for validation or low-text files, `429` for rate
limits, `500` for ingestion failures, and `502` for query-provider failures.
