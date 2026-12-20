# LongMemEval-S reader transfer

Use this opt-in experiment in the extraction worktree. The input is the pinned
public S file from [the holdout protocol](../evidence_holdout.md). No internal
labels, prompt examples, storage writes or agent adapters are needed.

## Persistent PostgreSQL offline checks

Use a dedicated network-isolated pgvector PostgreSQL 16 container with a
named data volume, local trust and loopback-only listening. From the repo
root set `PYTHONPATH=memorii:evals/source_extraction`. The first two commands
are one-time setup on an empty database. The remaining checks use committed
tables across independent sessions.

```sh
dir=evals/source_extraction/longmem_transfer
python3 -m longmem_transfer.corpus "$DATA" "$DB"
docker exec -i "$DB" psql -X -U postgres -v ON_ERROR_STOP=1 < "$dir/channels.sql"
bash "$dir/corpus_models.sh" "$DB" index 352
docker restart "$DB"
python3 -m longmem_transfer.check_corpus "$DATA" "$DB"
docker exec -i "$DB" psql -X -U postgres -v ON_ERROR_STOP=1 < "$dir/check_channels.sql"
python3 -c 'import json,sys,pathlib; from longmem_transfer.retrieve import dataset; print(json.dumps(dataset(pathlib.Path(sys.argv[1]))[352]["question"]))' "$DATA" | bash "$dir/corpus_models.sh" "$DB" read 352
```

The index command accepts multiple zero-based history positions. Each
history commits independently. The smoke check uses a small history with
both populations. The controlled hint transaction rolls back. These checks
measure database plumbing only. They do not generate live hints or issue
answer grades. The existing direct run below still builds temporary indexes.

## Standard direct run

Use a private new output directory, the pinned public dataset, the Docker
worker and checkpoints described below, and a separately approved dollar
limit. The runner reads OPENROUTER_API_KEY or the dedicated Mac Keychain
entry. A full run can generate one discovery request per eligible turn for
each history, plus planning, reading, grading and retries. Previous reader-only cost
estimates do not cover this work.

Conversation search runs by default in a second local Docker scoring session.
It uses more memory and CPU but adds no provider requests. PostgreSQL BM25
and ColBERTv2 search overlapping three-turn windows within each conversation
(stride two, including a final pair). Each message contributes at most once
per window ranking. Qwen3, Luna and the grader see only original messages.
The search record's `conversation` entry lists the number of windows and
ranked member IDs for each search in order. Singletons use message search.

Luna checks the initial ranked originals once per eligible question, including
when Terra reads. It can request one grounded follow-up using the same indexes.
Identifier searches share this allowance. Each admitted match brings every
eligible turn in its conversation into Qwen3 reranking. Inspect
`planning` and `follow_ups` in each search record. Missing planning retains
the original evidence for diagnostics and prevents normal grading. Use a new
output directory for this version.

```sh
export PYTHONPATH=memorii:evals/source_extraction PYTHONDONTWRITEBYTECODE=1
python3 -m longmem_transfer "$DATA" "$WORK/indexed" --budget-usd "$APPROVED_USD"
```

Luna handles discovery, reading and strict assessment. Use `--reader terra`
in a fresh directory to change only the reader model. Independent runs can
generate different hints. Compare the sealed search records before attributing
any difference to the reader. Repeat the exact command to reuse accepted
requests under the same budget. Unknown charges stop the run.

Both generated Q&A and high-confidence mention postings are mandatory
search channels. Empty accepted sets are valid. Each search record reports
source counts, discarded proposals, candidates, seeds and the final originals.
The `conversation_ranking` records scores before pruning to 32 originals
within 24,000 UTF-8 bytes. Even a planning seed can be discarded.
Unavailable discovery leaves original search diagnostics
and prevents a normal score. The final indexed-results.json contains strict
grades. Official benchmark judging is separate.

## Historical controls

The same evidence-aware reader and its timeline variant see the same whole
originals. Both use registered prompts, exact quotation binding, the same
clock, limits on reader attempts and the same checker. The only generated
supplement in B is its pre-draft timeline. Its original response must pass
the ordinary rules. No alternative locator is substituted.

Treat times as UTC wall time. Drop empty turns and any session recorded after
the question. Preserve occurrence identity across time sorting and repeated
session IDs. There are 402 positive cases with consistent session and turn
annotations and no future reference. Report the 438 aligned positives, 32
disagreements, 30 abstentions and overlapping 44 future-reference cases too.
Avoid treating the absence of future evidence as reader error.

Search covers every eligible original within a 1,024-turn cap, then at most
24 candidates and 12 whole turns within 24,000 UTF-8 bytes. One focused
follow-up and the normal planner apply. Indexes use the raw transcript.
Only this historical control omits generated Q&A and entity hints. Postgres BM25 is
fused with exhaustive ColBERTv2 MaxSim over all turns. Long token sequences
are divided at the encoder's 509 content-token boundary. Maxima are taken
over tokens across all chunks of each turn. Qwen3 scores original candidates.
This comparison changes the discovery profile from the development worlds.
The additional keyword-only diagnostic cannot be used as a live ranking.

## Running

Start in the checkout root with the project environment active. Set DATA to
the public dataset folder and WORK to an empty private directory. Keep
outputs from separate releases and budgets apart. All runs require the
exact evaluation code named in retrieve.py.

```sh
export PYTHONPATH=memorii:evals/source_extraction PYTHONDONTWRITEBYTECODE=1
python3 -m longmem_transfer.lexical "$DATA" "$WORK/keyword.json"
python3 -m longmem_transfer.measure "$DATA" "$WORK/keyword.json" "$WORK/keywords-scored.json"
python3 -m longmem_transfer.compare "$DATA" "$WORK/keyword.json" "$WORK/controlled" --cap 15
python3 -m longmem_transfer.transcript_control "$DATA" "$WORK/cpu"
python3 -m longmem_transfer.measure "$DATA" "$WORK/cpu" "$WORK/search-results.json"
```

The controlled mode uses empty responses and a local grade fixture. It cannot
report answer accuracy. The CPU command requires the existing memorii-pg-search
model image, memorii-search-checkpoints volume and pgvector/pgvector:pg16.
The Docker workers have no external network.

On Apple Silicon the alternative command below keeps Postgres in Docker and
uses the same checkpoints locally in a disposable Python environment. The
Metal path uses a full float32 CPU pass of the same Qwen3 checkpoint when
an input exceeds 8,192 tokens. That bounds attention memory without shortening the
source. The original pre-recovery packet prefix is pinned by its manifest
digest. The December recovery retains the intermediate worker's digest for
ordinary-length rows and the full-precision worker's digest for recovered
inputs. A new run has no parent and uses the current policy for every row. Place
the checkpoint directories named by the revisions in pg_search/checkpoints.py
under WORK/models. The local model process verifies them before reading any
turns. Install torch 2.9.1, transformers 4.57.3, tokenizers 0.22.2, safetensors
0.7.0, numpy, psycopg[binary] and pgvector into WORK/gpu using Python 3.12.
Select one device for the whole run. Hardware arithmetic can change ordering.

```sh
bash evals/source_extraction/longmem_transfer/run_device.sh "$DATA" "$WORK"
```

This command resumes the first missing history. It starts a new process every
five questions to release Metal graph caches. The final pass verifies all
500 packet seals before calculating retrieval metrics.

Live mode requires explicit spend approval and the dedicated macOS Keychain
item. Set RANKS to the completed cpu or device directory. Choose CAP of 2
for a deterministic sample of 50 questions or 15 for all 500. The cap covers
both views, retries and grading. An unknown charge stops dispatch. Rerun the
same command on the same inputs for verified receipt replay. Changing a
sealed input requires a new run directory.

```sh
python3 -m longmem_transfer.compare "$DATA" "$RANKS" "$WORK/live" --cap "$CAP" --live
```

Normal predictions are sealed before selecting whole reference sessions from
the same history. That separate diagnostic may exceed 12 turns. It uses a
240,000-byte request ceiling for both arms and the existing output bound.
The grading step runs after both seals. It uses a separate anonymized Luna
assessment with the question, public benchmark answer and verdicts with
validated passages. Answer and grounding judgments are provisional. They
are not official leaderboard results or independent human review. Report
capture of marked turns and sessions separately. A matching session can
still contain the wrong turn. A complete proof additionally requires the
right answer, supporting quotations, all annotated sessions and turns and
no uncovered question parts. Neither failed calls nor empty replies are
correct abstentions. Record missing cells and withhold full-cohort claims
until every required result is available.
