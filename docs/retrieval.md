# Retrieval baseline

Phase 2 uses vector-only retrieval. The query embedding is created through the
configured embedding provider; `nomic-embed-text` receives the
`search_query: ` prefix. PostgreSQL ranks chunks by pgvector cosine similarity
and returns their ID, filename, page, section, content, and score.

Search includes only chunks whose document status is `ready`, whose embedding is
present, and whose `embedding_model` matches the configured provider model.
`RETRIEVAL_TOP_K` sets the default result count (8); a request may override it
with `top_k`. `RETRIEVAL_CANDIDATE_TOP_K` retrieves 20 candidates from both
vector search and PostgreSQL full-text search; those lists are merged with
reciprocal rank fusion using `RETRIEVAL_RRF_K` (60) before the final result
count is applied.

`RETRIEVAL_MIN_SIMILARITY` applies to the best cosine-similarity score from the
vector candidate list (0.3). The fused RRF score is not used as the retrieval
gate because it uses a different scale. When no vector passage is found or the
best cosine score is below the gate, the API returns the standard refusal
without calling the LLM. Tune the threshold against the evaluation set before
production use.

The answer uses numbered passages and validates citation numbers against the
retrieved range. Separately, each citation-bearing sentence is checked for
capitalized names, numeric values, dates, and amounts; all extracted facts must
appear in its cited passage after case-folding and whitespace normalization.
The API returns sentence-level support results and missing facts. This
deterministic check is an evidence-presence heuristic, not a complete semantic
entailment check.

Query timings, passage IDs, similarity, token counts, model, errors, and the
count of unverified cited sentences are persisted in `query_logs`. The
evaluation harness reports `groundedness_rate`, the share of citation-bearing
sentences whose extracted facts are all present in the cited passages; this is
distinct from the expected-source groundedness metric. The estimated cost is
zero for Ollama. Keyword search and reranking are intentionally not part of
this baseline.
