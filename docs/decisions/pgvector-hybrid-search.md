# ADR: PostgreSQL pgvector and Hybrid Retrieval

## Context

The system needs vector semantic search, document metadata, keyword matching,
query logs, and a straightforward local/deployment stack.

## Options

- PostgreSQL with pgvector plus PostgreSQL full-text search
- A separate vector database
- Vector search alone

## Decision

Use pgvector and PostgreSQL FTS in the existing database. Merge vector and
keyword rankings with reciprocal rank fusion. This keeps ingestion and retrieval
metadata in one database and avoids a second infrastructure service.

## Consequences

The setup is simple and preserves SQL filtering and transactionality. Ranking
quality depends on tuning RRF and thresholds. Large independent vector workloads
may eventually require dedicated vector infrastructure or connection/tuning
changes.
