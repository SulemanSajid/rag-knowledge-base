# Resume and Interview Material

Use the verified entry below. Do not add "deployed publicly" or claim reranking
until those items exist.

## Resume Entry

**Production RAG Knowledge Base | Personal project** | Python, FastAPI,
PostgreSQL/pgvector, Docker

- Built a document Q&A backend supporting PDF, DOCX, TXT, CSV, and EML ingestion,
  with PostgreSQL storage, pgvector cosine search, PostgreSQL full-text search,
  reciprocal-rank fusion, citations, and explicit refusal handling.
- Created a 46-question evaluation set across 24 factual, 7 keyword, 7
  multi-chunk, and 8 unanswerable questions; hybrid retrieval improved measured
  groundedness from 26.3% to 73.7% and refusal accuracy from 69.6% to 97.8%.
- Added API-key authentication, fixed-window rate limiting, CORS controls,
  upload limits, provider retries/timeouts, structured per-stage latency logs,
  migration checks, and GitHub Actions tests.
- Documented architecture, data model, retrieval, prompts, evaluation, security,
  operations, limitations, and architecture decisions.

## Metrics to State

- Vector-only baseline hit rate: 100.0%
- Vector-only baseline MRR: 98.2%
- Vector-only baseline groundedness: 26.3%
- Hybrid RRF groundedness: 73.7%
- Hybrid RRF refusal accuracy: 97.8%
- Hybrid RRF p95 total latency: 6.954 seconds
- Ollama cost estimate: $0.00/query
- Backend tests: 74 passing

These numbers come from the committed 46-question corpus and are not a claim
about performance on arbitrary documents or hosted production traffic.

## Honest Gaps

Do not state that the project has a reranker or live public deployment yet.
The reranker and complete Next.js frontend remain unfinished, and no latency
or cost optimization has been measured after implementation.
