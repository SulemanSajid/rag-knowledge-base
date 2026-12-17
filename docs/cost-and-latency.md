# Cost and latency

## Latest measured evaluation

The hybrid RRF evaluation ran 46 questions against the full 12-document corpus.
No API costs were incurred because the current generation provider is local
Ollama.

| Metric | Hybrid RRF run |
| --- | ---: |
| Total p50 latency | 4,293 ms |
| Total p95 latency | 6,954 ms |
| Embed p50 / p95 | 42.9 / 118.0 ms |
| Retrieve p50 / p95 | 46.6 / 116.8 ms |
| LLM p50 / p95 | 4,207.6 / 6,846.8 ms |
| Estimated average cost | $0.00/query |

The LLM stage is the largest latency bottleneck. The next latency work should
compare a faster model or a context-trimming change while preserving the 46
question evaluation scores. Retrieval itself is under 117 ms at p95.

## Monthly cost estimate

For Ollama, both embedding and generation are local to the Ollama host; the
direct API cost is $0. At 1,000 queries per month, the estimated model cost is
$0.00. Compute cost for hosted Ollama or GPU infrastructure separately. The
current estimate does not include electricity, server hosting, database, or
network egress.

## Cost tracking

Query logs persist prompt tokens, completion tokens, model, and an estimated
cost field. Ollama costs are recorded as zero. When a hosted provider is added,
set the provider-specific rate and update cost calculation in the query
pipeline.
