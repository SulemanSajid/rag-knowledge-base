# Evaluation

The evaluation set contains 46 hand-authored questions in
[`eval/questions.jsonl`](../eval/questions.jsonl), including answerable,
multi-document-style, keyword-heavy, and unanswerable cases.

Run the vector-only baseline from the repository root:

```powershell
docker compose exec backend python /eval/run_eval.py
```

The runner calls the local query API serially, reads each query's ranked chunk
IDs from `query_logs`, and saves a JSON report under `eval/results/`. It also
stores aggregate metrics in the existing `eval_runs` table. Use
`--limit 2 --no-persist` for a short smoke run, `--top-k 5` to override the
configured retrieval count, `--config-name` to label an experiment, or
`--no-persist` to skip the summary row in `eval_runs`.

The report includes hit rate at k and MRR over answerable questions,
evidence-based groundedness (the expected evidence phrase occurs in a cited
chunk), exact expected-answer substring match, refusal accuracy, p50/p95
latency per stage, and estimated cost. Exact answer matching is deliberately
strict and is not a semantic judge. Ollama estimated cost is zero. Failed API
requests are retained in the report and counted; check the per-question errors
before interpreting aggregate scores.

## Results

| Run | k | Hit rate @k | MRR | Groundedness | Exact answer match | Refusal accuracy | p50 / p95 total ms | Avg cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Vector-only baseline | 8 | 1.000 | 0.982 | 0.263 | 0.370 | 0.696 | 3,576 / 6,303 | $0.000 |
| Vector-only, reduced context | 5 | 1.000 | 0.982 | 0.211 | 0.370 | 0.717 | 2,886 / 6,716 | $0.000 |

Both runs used the same full 12-document sample corpus and all 46 questions (38
answerable, 8 unanswerable); neither had API errors. Reports:

- Baseline: [`eval_20261217T142553Z.json`](../eval/results/eval_20261217T142553Z.json)
- Reduced context: [`eval_20261217T143432Z.json`](../eval/results/eval_20261217T143432Z.json)

The top-5 experiment retained retrieval hit rate and MRR, but did not improve
groundedness or p95 latency. Its better p50 latency and refusal accuracy are
small-set results and may reflect model output variability. Keep the configured
default at 8 until a repeated comparison demonstrates a reliable benefit.
An earlier run, [`eval_20261217T142120Z.json`](../eval/results/eval_20261217T142120Z.json),
used an incomplete database with only one expected source document ready and is
excluded from the comparison above.

## Error analysis

Representative failures from the full-corpus baseline:

| Questions | Category | Evidence |
| --- | --- | --- |
| q001, q002, q008, q016, q018, q019, q022, q025, q028, q033 | Missing citation | The expected source was retrieved, but the generated answer had no parseable `[n]` citation, so it was not counted as grounded. |
| q006, q009 | Refusal wording/flag mismatch | The model produced a paraphrase of the refusal instead of the required exact text; `refused` remained false. |
| q014, q021, q023, q024, q027, q029, q030, q032, q034, q036, q038 | Answerable question refused | Expected source documents were retrieved, often at rank 1, but the model returned the refusal. |
| q043 | Unanswerable response classification | The model said it could not find the price, but not with the exact required text; it was marked as a non-refusal. |
| q046 | Unsupported claim | A shipping passage was retrieved, but it does not identify the overnight carrier. The answer discussed other shipping details instead of refusing. |

The top-5 run changed some model responses despite unchanged source ranks (for
example q023 changed from a refusal to an uncited answer). This points to
generation/citation adherence—not retrieval rank—as the next quality issue to
address. The reported groundedness metric is evidence-string and citation based;
no LLM judge was used, and answer semantics still require manual review.

## Next iteration

Keep vector search and `RETRIEVAL_TOP_K=8` as the retrieval baseline. Improve
generation behavior next: make citation requirements explicit for every
answerable response, normalize paraphrased refusals consistently, and add
regression cases for unsupported claims such as q046. Re-run the same question
set after each isolated change.
