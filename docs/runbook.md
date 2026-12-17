# Runbook

## Deploy Locally

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
curl.exe http://localhost:8000/health
```

## Check Logs

```powershell
docker compose logs --tail=200 backend
docker compose logs --tail=200 postgres
```

Pipeline logs include stage names and latency. Query logs include the provider
model, prompt/completion tokens, retrieval IDs, scores, and errors.

## Symptom Guide

### Document stuck in processing

Check backend logs and the document error field. Restarting ingestion requires
delete/re-upload or a purpose-built repair job; there is currently no background
retry queue.

To re-run a failed ingestion locally, delete the document with
`DELETE /documents/{id}` and upload the original file again. If the document
failed with a provider error, confirm provider availability before re-uploading.

### LLM unavailable

The query endpoint returns HTTP `502` and records the provider error. Verify
`OLLAMA_BASE_URL`, model availability, timeout, and Docker network access.

### Slow queries

Review `embed_ms`, `retrieve_ms`, `llm_ms`, and `total_ms` in query logs or the
evaluation report. The measured RRF run spends most time in the LLM stage.

### Database unavailable

Check `/health`, PostgreSQL status, credentials, migrations, disk usage, and
container logs.

### Rate limit exceeded

Rate limits are per API key or client IP and return HTTP `429`. Increase
`RATE_LIMIT_PER_MINUTE` only after verifying capacity.

## API-Key Rotation

Set a new `API_KEY`, restart the backend, and distribute the secret through
deployment environment settings. The old key stops being accepted after restart.

## Backup and Restore

Use PostgreSQL-native backups and test restore procedures before production use.
The Docker volume is not a substitute for an external backup.
