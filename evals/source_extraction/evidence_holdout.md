# Transfer checks for evidence reading

The 16 paired English and Spanish scenarios are development cases. Count a
translation, alternate ending, shared message history or abstention variant
with its original family for any split or uncertainty estimate. Do not use
any of the external questions or annotations as prompt examples. Freeze the
reader, retrieval policy, limits, failures and success measures before joining
labels. Store dataset files outside the checkout. No model calls are made
by [the inventory](evidence_holdout.py).

| Independent check | What it tests | How to report |
| --- | --- | --- |
| [LongMemEval-S](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned) | Updating facts over time, evidence across sessions, abstentions | Use all 500 questions, with separate categories and abstention results. Pair full history with evidence sessions selected from that same history. |
| [EnterpriseRAG-Bench](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench) | Workplace identity, competing documents, missing evidence, completeness | The 500-question index includes 470 rows with document IDs, 93 with multiple IDs. The corpus must be staged separately before retrieval. Report document measures only where annotations exist. |
| [SQAC](https://huggingface.co/datasets/PlanTL-GOB-ES/SQAC) | Independently written Spanish questions and extractive spans | Use the 1,910 test questions as a separate language transfer check. It cannot establish cross-message reasoning quality. |

## Reproduce the local inventory

Download these pinned public files under the names shown. Retain upstream
attribution and terms. Use a separate environment with DuckDB to read the
workplace index. No benchmark code or remote dataset scripts are executed.

- [longmemeval-s-98d7416c.json](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json)
- [longmemeval-oracle-98d7416c.json](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_oracle.json)
- [enterprise-questions-69916e31.parquet](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench/resolve/69916e31c68aa5963c00248fd7f0bc12d04fd235/data/questions/test.parquet)
- [sqac-test-f9928e88.json](https://huggingface.co/datasets/PlanTL-GOB-ES/SQAC/resolve/f9928e8819596a601b8887cc5f8598b15d589a82/test.json)

```sh
uv run --isolated --no-project --with duckdb python evals/source_extraction/evidence_holdout.py "$CORPUS_DIR"
```

## Safeguards for interpreting results

- All LongMemEval-S histories exceed the development scan limit of 256
  individual turns. Index the whole eligible history before retrieving twelve
  original turns. Measure any omitted history separately. Session-level search
  and turn-level search have different retrieval units.
- The upstream evidence-only file pairs the same questions with different
  timestamps in all 500 cases, including 293 different calendar dates. Use
  the provided `history` function on S for both views. It retains the exact
  S clock and role/content and drops answer flags and label-bearing IDs.
  The reference-only switch belongs exclusively to the evaluator after all
  ordinary predictions are sealed. It must never populate a search index.
- In 13 full histories some session IDs repeat. Use position within each
  original history for occurrence identity. Ambiguous reference selection
  fails closed. In 356 controls even the evidence sessions exceed twelve
  turns. Report a reader with the full evidence sessions as a separate
  diagnostic with its own context length. Do not credit it as top-twelve.
- Session and marked-turn labels agree for 438 answerable questions.
  Preserve the other 32 as a separate label-disagreement group. Report the
  30 abstentions separately. Keep original reference IDs and marked turns
  for their respective metrics. No synthetic strict-score conversion.
- Report paired changes, errors and call costs within each dataset. Require
  replication on previously unseen histories before promoting the reader.
  These public tests cannot rule out pretraining overlap or replace blind
  assessment on independent workplace conversations in both languages.
