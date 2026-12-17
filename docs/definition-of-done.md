# Definition of Done

This checklist distinguishes verified local implementation from external
deployment and media work that is not available in the repository.

## Completed

- [x] Upload, query, citations, and explicit refusal behavior work locally.
- [x] Hybrid vector/full-text retrieval is implemented and compared with
  the vector-only baseline.
- [x] The evaluation set contains 46 reproducible questions.
- [x] Results, groundedness, latency, cost, and error analysis are documented.
- [x] External embedding and LLM calls use timeouts and retry policies.
- [x] API-key authentication and rate limiting are implemented.
- [x] Structured pipeline logs and `/health` are implemented.
- [x] `pytest` passes locally.
- [x] Docker Compose configuration is valid and contains backend/PostgreSQL.
- [x] The Next.js frontend supports upload, document management, queries,
  citations, refusals, Docker Compose, component tests, and Playwright.
- [x] The documentation set, runbook, security notes, limitations, and ADRs are present.
- [x] `.env` is ignored and no real API-key pattern was found in tracked source.

## Partially Completed

- [ ] A reranker is not implemented, so reranking cannot yet be compared.
- [ ] A latency/cost bottleneck is identified, but no optimization has been
  measured after a code change.
- [ ] Chunk tuning and refusal-threshold tuning are documented as remaining
  experiments.

## Not Completed

- [ ] Public URL and preloaded live sample dataset.
- [ ] Public deployment rollback and live-URL smoke verification.
- [ ] Two to three minute demo recording and screenshots.
- [ ] Live `/docs` URL in README.
- [ ] Full reranker implementation and reranker experiment comparison.

## Verification Commands

```powershell
& ".\.venv\Scripts\python.exe" -m pytest -q
docker compose config --quiet
```

The project should remain labeled "Personal project, backend runs locally"
until the public deployment and reranker items are completed.
