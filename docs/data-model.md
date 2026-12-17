# Data Model

## Tables

### documents

Stores filename, file type, content hash, ingestion status, error, page count,
and upload time. `content_hash` is unique for idempotent uploads.

### chunks

Stores document ownership, chunk position, page/section metadata, text, token
count, embedding vector, embedding model, and an English generated `tsvector`.

### query_logs

Stores questions, answers, refusal status, retrieved chunk IDs, top similarity,
per-stage timings, token usage, estimated cost, model, errors, and timestamp.

### eval_runs

Stores aggregate evaluation configuration and metrics.

### schema_migrations

Records applied migration versions.

## Relationships

```mermaid
erDiagram
  DOCUMENTS ||--o{ CHUNKS : contains
  DOCUMENTS {
    uuid id PK
    text filename
    text file_type
    text content_hash UK
    text status
  }
  CHUNKS {
    uuid id PK
    uuid document_id FK
    int chunk_index
    int page_number
    text section_title
    text content
    vector embedding
    text embedding_model
    tsvector tsv
  }
  QUERY_LOGS {
    uuid id PK
    text question
    text answer
    boolean refused
    uuid[] retrieved_chunk_ids
  }
```

## Indexes

- HNSW cosine index on `chunks.embedding` for approximate cosine nearest-neighbor
  search.
- GIN index on `chunks.tsv` for PostgreSQL full-text matching and ranking.
- `chunks.document_id` index for document/chunk listing and cascade deletion.
- Unique `documents.content_hash` index for duplicate detection and idempotency.

## Migrations and Re-embedding

Startup migrations create the initial schema and migrate the vector column to
the configured `EMBEDDING_DIMENSIONS`. The startup check also detects an
embedding-model mismatch, even when the vector size is unchanged.

Changing embedding model or dimensions sets mismatched existing vectors to
`NULL` and rebuilds the HNSW index. Those documents must then be re-ingested
with the new provider before they participate in retrieval. Document status
and chunk count may remain usable while old vectors are unavailable; vector
search explicitly filters `c.embedding IS NOT NULL`.
