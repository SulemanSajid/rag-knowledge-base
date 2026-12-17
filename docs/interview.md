# Interview Notes

## Why pgvector?

PostgreSQL + pgvector keeps documents, chunks, metadata, full-text search,
query logs, and evaluation data in one database. It avoids an additional vector
database for the current corpus and supports one deployable Docker stack.

## How retrieval quality is measured

The committed 46-question set measures source hit rate, MRR, cited evidence
groundedness, exact answer matching, refusal accuracy, stage latency, and cost.
Results are reported by run rather than inferred from a small smoke test.

## How hallucinations are controlled

The system uses a cosine-similarity retrieval gate, an answer-only-context
prompt, explicit refusal wording, citation validation, and deterministic checks
that cited evidence contains meaningful answer terms. These controls reduce risk
but do not guarantee that every claim is correct.

## What happens when the LLM is unavailable

The LLM client times out and retries retryable HTTP/network failures. Persistent
failure is logged and the API returns HTTP `502` with a temporary-unavailability
message.

## What is the slowest stage?

In the hybrid RRF run, the measured LLM stage was the bottleneck:
p50 4.208 seconds and p95 6.847 seconds. Retrieval p95 was 116.8 ms.

## How to scale by 100 times

Add worker queues for ingestion, shared Redis caching and rate limiting, read
scaling or partitioning for PostgreSQL, HNSW tuning, embedding/re-index
automation, and telemetry-based capacity alerts. Preserve document-level
isolation and re-embedding versioning.

## Prompt injection

Source passages are presented as source material and the prompt tells the model
to ignore instructions inside them. This is one defense; untrusted documents
still require content filtering and human review for high-risk use.
