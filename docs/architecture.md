# Architecture

## Components

- **FastAPI:** HTTP endpoints and request orchestration.
- **Ingestion:** format parsers, cleaning, section-aware chunking, embeddings,
  and transactional PostgreSQL writes.
- **Retrieval:** pgvector cosine search and PostgreSQL full-text search merged
  with reciprocal rank fusion.
- **Generation:** numbered context prompt, Ollama chat, citation validation,
  refusal normalization, and query logging.
- **PostgreSQL + pgvector:** documents, chunks, embeddings, FTS vectors,
  query logs, evaluation summaries, and migration state.

## Ingestion Flow

```mermaid
sequenceDiagram
  participant Client
  participant API
  participant Parser
  participant DB
  participant Embed
  Client->>API: POST /documents
  API->>API: Validate extension and size
  API->>DB: Check content hash
  alt Duplicate
    DB-->>API: Existing document
    API-->>Client: Existing document response
  else New document
    API->>DB: Create processing record
    API->>Parser: Parse / clean / chunk
    Parser-->>API: Chunks and metadata
    API->>Embed: Embed chunk texts
    Embed-->>API: Embedding vectors
    API->>DB: Save chunks and mark ready
    DB-->>API: Stored
    API-->>Client: Ready document
  end
```

## Query Flow

```mermaid
sequenceDiagram
  participant Client
  participant API
  participant Embed
  participant DB
  participant LLM
  Client->>API: POST /query
  API->>Embed: Embed question
  API->>DB: Vector search
  API->>DB: PostgreSQL FTS search
  API->>API: Reciprocal rank fusion
  alt Best vector score below gate
    API-->>Client: Canonical refusal
  else Evidence above gate
    API->>LLM: Chat with numbered passages
    LLM-->>API: Answer
    API->>API: Validate citations / normalize refusal
    API->>DB: Log query and timings
    API-->>Client: Answer and citations
  end
```

## Failure Handling

- Database startup failures prevent migrations and return an unhealthy status.
- Embedding model or dimension changes are migration-checked at startup; existing
  mismatched vectors are cleared and require document re-ingestion.
- Embedding and LLM calls have timeouts and retries for retryable errors.
- Document failures mark the document `failed` with an error message.
- Query provider failures are logged and returned as HTTP `502`.
- Low-text scans are rejected rather than silently indexed.

## Scaling

At substantially more data, move query embedding caching behind a shared cache,
replace in-process API-key/rate-limit state with Redis, run ingestion in a
worker queue, and monitor HNSW/GIN maintenance and PostgreSQL connection usage.
