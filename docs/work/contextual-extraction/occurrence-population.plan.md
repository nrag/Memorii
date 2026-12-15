# Preserving literal evidence during object population

- Work ID: occurrence-population
- Work type: implementation
- Delivery fidelity: Level 1, isolated training prototype
- Status: complete
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: object-population.plan.md
- Related WorkPlans: proposition-mapping.plan.md
- Canonical inputs: user request, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md, docs/design/statement_extraction_trial.md
- Expected outputs: direct comparison, offline evidence, verifier loss audit, live command

## Objective, completion contract and scope

One bounded milestone. Recover all predicted literal mentions alongside local group identity. Combine the grouped joint links with the independent scalar pass. Limit supplemental field questions by source proposition evidence and audit the prior verifier losses. Replay 25 training messages and both isolated continuations. Check frozen scores, all literal occurrences, ordinal translation, missing page handling, digest equality, changed verification and recovery. No labels or grammar in selection. No changes to strict grading, verification policy, prompts or storage. No external calls, other worlds, agent paths or certification by the implementer. Roll back by omitting the new option. No schema migration or public API impact.

## Design baseline, identity and change map

Base and head 76105bf79805f07021a9c4d1a343d8e8cbb81820 on codex/extraction-recovery with inherited tracked and untracked direct experiments. Preserve those and the separate main checkout. Parent control 21e5d2dc73144de44be707cd30d5047cc29c3e6cbaafa1b6da14bf002b50967a. Latest live object-population-live.fuw87q00/comparison.json 8de6504ab725ed86c5f05f449151f92c209926fd92ec17d70c19fdc8e6ea0a82 and progress.json 2f0ecb9e43d283cf11d8a6b027235b1dd69d2f3eb8da051378583881fc2712f5. The ungrouped broad field experiment is incomplete and outside reuse. Use only complete grouped outputs. No experimental coordinates in behavioral identifiers.

## Requirements, production_entrypoint_bindings and gates

Read-only occurrence_map found one script caller of object_comparison.run. Preserve default. Opt in to an occurrence trial using the same Trial, source permissions, request journal and resume. Rebuild saved groups and scalar slots. Rebind typed representatives onto original selected catalogue using contextual_projection.project, including citations and attributions. Score full occurrences throughout. Use missing_pages and PropositionFields before FieldExamination. Bind using bind_pair. Reuse only identical ordered typed verifier inputs. Send changed batches only through Trial.publish. No provider inference in offline projections. Only detached reporting may read expectations via contextual_scores.summarize. Graph questions continue to require unique starts on their own evaluated views.

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| Full literal occurrences and separate group identity | occurrence_archive, occurrence_population | repeated spans, indices, bad source | reproduce grouped and full outcomes | verified |
| Restrict questions and proof | proposition_fields | sibling, occurrence and malformed cases | compare question and target budgets | verified |
| Strict review and cost | inherited Trial and Ledger | changed batch and resume | audit 11 losses from saved verdicts | verified |

## Progress, review and delegation

Default model tier throughout. occurrence_map completed read-only binding inventory. proposition_filter is the sole writer of proposition_fields.py and test_proposition_fields.py. Coordinator owns the disjoint runner, archive, reports, documentation, and related tests. One targeted review at freeze. Use repository Python 3.12 with focused checks, identity scan, Ruff and Pyright. .github/workflows/pr-gates.yml has broader Python 3.11 static checks and CI shards beyond this local learning loop. No new prompt registry or CI job.

## Evidence and decisions

Saved report has complete grouped and combined results over 27 messages. Of 11 matched relationships absent after screening, three identical proposals passed when reviewed without the supplement. Keep all verdicts as recorded. Defer paid evaluation to the operator.

## Candidate freeze

Local implementation b4d365f0968992b2ce5ec4b3cc29cb32888189ac5c8e8b3352f89bc22a585294 on the inherited base. Changed evals/source_extraction/belief_worlds/object_comparison.py, added occurrence_archive.py, occurrence_population.py, proposition_fields.py and two matching tests. Extended the tooling path inventory, README and contextual design. The older occurrence_trial.py was restored byte-identically after a local filename collision. The fingerprint checks invalidated early runs during edits. Frozen rerun reproduced all historical control stages exactly and the 18 focused tests, scoped Pyright and Ruff passed. The proposition_filter worker finished with 13 tests. No writer remains active on candidate code. Controlled harness replayed the same pre-verification results including a simulated interruption, a malformed response and a complete restart with no new sends. Offline report occurrence-population-offline.q15jrlr2/comparison.json SHA256 b5a851ddc9d714b83c4687716c8340247562c976b6296cf75b2fa49b7e7d0c9f. No live execution. Claims after filtering remain unmeasured when the verifier input changes.

## Verification, evidence and review

From the extraction checkout using shared Python 3.12.16, Ruff 0.17.6 and Pyright 1.1.414. The shell launcher selects the shared interpreter. For local developer checks set PATH to include the main checkout's .venv/bin and PYTHONPATH to memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
files=("$bw"/{object_comparison,occurrence_population,occurrence_archive,proposition_fields}.py "$ev"/test_{occurrence_population,proposition_fields}.py memorii/memorii/tools/identity_hygiene.py)
ruff check --no-cache "${files[@]}"
pyright --pythonpath "$(which python)" "${files[@]}"
git diff --check
bash -n $ev/run_object_comparison.sh
python -BP -W error -m pytest -p no:cacheprovider -q --tb=short "$ev"/test_{occurrence_population,proposition_fields,object_population,mention_grouping,proposition_mapping,referent_comparison,contextual_archive,contextual_population,schema_population,population_binding,participant_typing,offline_repairs}.py
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
(cd memorii && python -BP -W error -m pytest tests/unit/tools/test_identity_hygiene.py -p no:cacheprovider -q --tb=short)
bash "$ev"/run_object_comparison.sh --preserve-mentions
python -BP -W error /private/tmp/memorii-vineyard-replay/occurrence-run-check.py
bash "$ev"/run_object_comparison.sh
```

All final commands exited zero. 115 extraction checks and 177 identity checks passed. No change in the default offline arms or paired results against the prior object-population-offline.ib2rnuux report. Scoped static checks and identity scan passed. Controlled evidence occurrence-population-controlled.7vgpa4vw/comparison.json SHA256 060148fe13b97c06063f44ebfb6d4623d7caebf608328e77ed7c047c0049b051 under /private/tmp/memorii-vineyard-replay. The local harness intercepts the HTTP boundary using saved proposals, exercises 41 field pages and 13 synthetic abstention batches plus two failed sends. The last restart reused 54 successes. These are plumbing checks only. Targeted read-only occurrence_review checked occurrence preservation, eligibility and exact verifier reuse with no findings. The coordinator reproduced all score counts and validated the journal against the combined report, including per-proposal grading of [all eleven losses](occurrence-verifier-losses.md).

## Outcome and limits

A+C on full occurrences keeps 138 exact and 126 correctly typed matches from 312 predictions. It retained 26 of 146 strict relationship matches after verification and 17 of 90 scalar matches. Only 16 of 26 graph questions have unique starts in that view, versus 19 on grouped objects. Six answers match on each. Shared evidence reduces 1,765 target choices to 437. The saved filter retained 39 of 41 correct links before screening and all 18 exact citations. Of the 437 choices, 209 include an occurrence omitted by the representative catalogue. Filtered prior responses cannot predict those outcomes. No new controlled decisions count toward quality. The direct implementation is locally verified at Level 1 only. Live inference, CI and promotion are outside the completion contract.

remaining_validated_p1_p2: []

## Next action

None for this prototype. The operator can use the documented --preserve-mentions --live command to measure the new requests.
