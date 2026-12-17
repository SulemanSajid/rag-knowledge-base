# Security

## Authentication

`X-API-Key` authentication protects document and query routes when `API_KEY` is
set. When `ENVIRONMENT=production`, startup fails unless the key is non-empty.
Development may use an empty key for local testing.

## Secrets

API keys and database credentials are read from environment variables. `.env`
must remain untracked, and `.env.example` contains placeholders only.

## Rate Limiting and CORS

High-cost POST routes use an in-process fixed-window limit. It resets on process
restart and is not shared across replicas; Redis or a managed limiter is required
for horizontally scaled deployments. CORS origins are configurable.

## Upload Safety

Uploads are limited by size and extension. Duplicate content hashes are rejected
by returning the existing document. Low-text extraction fails rather than
silently indexing empty content.

## Logging

Logs avoid document-content and full-message payloads. Query logs retain
questions, answers, retrieved IDs, scores, timings, usage, and errors. Data
retention and deletion policies have not yet been implemented.

## Prompt-Injection Defenses

The system prompt tells the model to ignore instructions found inside source
passages and answer only with cited context. This is a defense-in-depth
measure, not a guarantee: malicious documents can still affect model behavior
and cited answers should be reviewed.
