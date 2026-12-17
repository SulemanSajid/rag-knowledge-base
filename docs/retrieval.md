# Retrieval baseline

Phase 2 uses vector-only retrieval. The query embedding is created through the
configured embedding provider; `nomic-embed-text` receives the
`search_query: ` prefix. PostgreSQL ranks chunks by pgvector cosine similarity
and returns their ID, filename, page, section, content, and score.

Search includes only chunks whose document status is `ready`, whose embedding is
present, and whose `embedding_model` matches the configured provider model.
`RETRIEVAL_TOP_K` sets the default result count (8); a request may override it
with `top_k`. `RETRIEVAL_MIN_SIMILARITY` sets the retrieval gate (0.3). When no
passage is found or the best score is below the gate, the API returns the
standard refusal without calling the LLM. Tune the threshold against the
evaluation set before production use.

The answer uses numbered passages and validates citations against the retrieved
range. Query timings, passage IDs, similarity, token counts, model, and errors
are persisted in `query_logs`; the estimated cost is zero for Ollama. Keyword
search and reranking are intentionally not part of this baseline.
