# Replaying the reviewed Vineyard questions

From the checkout root, with the project environment active, run

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -B -m vineyard_replay --out "$(mktemp -d)/results"
```

Add `--postgres` to run local Postgres and ColBERT with frozen Qwen
scores. This needs the [offline backend](../evidence_reading/README.md)
images and model volume. No provider or host is contacted. The output
directory must be new. Compare Postgres results to the historical Postgres
rows. Local lexical results are a separate control.

The 27 synthetic messages have 25 common originals and two exclusive
endings. Each history uses local position 26 for its own ending. The
frozen input contains 30 questions, saved Q&A and mentions with explicit
UTF-8 occurrences, prior message dependencies and a digest-keyed pointwise
cache. No model generates these again. The current retrieval planner,
projection read validator, search and selector run on each visible
history. The confidence cutoff is 95 percent. Use the separate direct
runner to test generation and answer quality.

The runner seals `retrieved.json` before opening the reference and historical
files. In `comparison.json`, compare raw, enriched rank-only and enriched
selection at six. The packet is chronological. Top twelve uses candidate
order. All metrics credit a single coherent proof alternative. The complete
count measures whether all originals in one proof survived selection.
These are development results and say nothing about unseen-world accuracy.

The historical rows reproduce the focused-search prototype and the direct
comparison at b557ebe2. Never tune retrieval on the IDs or use these
files as production input. The old experiments are separately archived.
