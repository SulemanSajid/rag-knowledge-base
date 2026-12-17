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

- HNSW cosine index on chunk embeddings.
- GIN index on generated full-text vectors.
- Chunk document-index lookup and unique document content hashes.

Changing embedding dimensions is migration-controlled. Re-ingesting every
document is required when changing the embedding model or dimensions because
existing vectors cannot be interpreted by a different model.
