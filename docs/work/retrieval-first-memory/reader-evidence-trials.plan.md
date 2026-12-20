# Direct reader evidence and history trials

- Work ID: reader-evidence-trials
- Work type: implementation
- Delivery fidelity: Level 1, direct synthetic experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-19
- Last updated: 2026-12-19
- Parent WorkPlan: None
- Related WorkPlans: ranked-reader.plan.md
- Canonical inputs: codex/extraction-recovery at 8f057427, same approved bilingual export, original rankings and ranked-support-live
- Expected outputs: paired direct evaluation, saved receipt checks and independent corpus selection

## Objective and completion contract

Test minimal sufficient claims and quotations, a question-scoped record of
events, and both together. Keep the prior reader as the control. Verify
original seals offline first. Compare fresh proposals on all 32 packets with
the same strict evaluator. Separate provider failures, provisional correctness
and citation measurements. Gains are experimental outcomes. Identify an
external holdout without using its answers to tune or sending it to a provider.

## Scope, constraints and design baseline

User-approved trials under spec 10.6, IMPLEMENTATION_RULES, prompt_contracts,
retrieval_first_memory, semantic_temporal_retrieval and message_retrieval_ownership.
Only selected originals can establish an answer. Preserve every guard, label,
rank, time cut, provider budget and scorer. No Hermes, installed runtime, storage,
schema migration, certification, shared prompt registry or workflows. The separate
dirty release worktree is unrelated. The experiment is opt-in and rolls back by
running the prior ranked reader. Higher fidelity gates deferred.

## Requirement coverage ledger and change map

- Keep the fixed 24 candidate order and twelve originals. Replay the saved
  baseline receipts through DirectComparison and Reader. Keep one bounded
  journal across fresh arms. Seal before joining private answers.
- Add registered opt-in prompts and typed source-bound event cues. No inferred
  support. Test exact source checks, prompt identity, lineage and malformed rows.
- Compare all arms on identical questions. Report failures and actual usage.
  Select external data by labels available, domain, language and independence.
- No production entrypoint bindings. Private trial identities include policy,
  implementation and registration. No durable domain coordinates change.

## Delegation, progress and review log

Coordinator is sole writer. reader_preflight is a bounded read-only path check
on the saved reader and journal. Review the frozen direct path before closure.
No GitHub workflow directly selects the private trial. Use focused Python 3.12
checks with PYTHONPATH=memorii:evals/source_extraction and no host calls.

## Current state, evidence and decision log

Baseline has 27 complete packets, 77 of 98 required sources cited and 120
citations, with 21 provisional correct answers. The workbook and prior
implementation hashes matched before editing. 14 missing sources reached
the reader. This motivates a reader-only comparison before retrieval changes.

## Blockers and limits

Repeated bilingual histories are development data. Fresh replies are needed
for changed prompts. Unreviewed answers remain provisional.

## Progress and evidence log

The read-only preflight traced the direct, prompt and Journal boundaries.
The coordinator confirmed that old packets and receipts require the original
request shapes, a separate timeline draft input and a rechecked control.
Implementation uses registered draft v3/v4/v5, passages v3 and timeline v1.
The timeline can inform a draft but cannot establish proof.

Replayed 32 exact control seals and 83 receipts before dispatch. All 96
controlled trials ran on those public packets, using 32 distinct timeline
requests. The 70 initial checks and 13 timeline tests passed. The live
trial is reader-history-live-1 under /private/tmp/memorii-evidence-review.
Question 3 exhausted both timeline attempts. Preserve incomplete outcomes,
rejected attempts and the budget. Do not alter prompts during the comparison.

Staged hashed public data separately. LongMemEval-S is longer than the
256-message scan in all 500 cases. Keep oracle and full histories separate.
No outside data enters the synthetic evaluation.

## Verification commands and results

From the extraction-recovery checkout under the private worktrees folder,
use the main checkout's Python 3.12.16 environment, PYTHONDONTWRITEBYTECODE=1
and PYTHONPATH=memorii:evals/source_extraction. Use the commands in
[the runner README](../../../evals/source_extraction/evidence_reading/README.md#compare-minimal-proof-and-timelines).
The source is luna-ranked12.isPMwaH2, control ranked-support-live and
approved workbook evidence-en-es-approved.json beside the local review.
Control digest 02adf8eda3e4359439ecedd16565a4a8c63a9f6230830ca2c10b03faaa730b48.
Control predictions SHA-256 4529881727ae323203069e8070c287bac29ae526c2b2dc2371884e573d3f1b7d.

- reader-history-offline-2 reproduced 32 sealed controls. No provider calls.
- First live a885f443dfb22866bb72a4cd8fb41f5f84f2b487d5813ea77909d2aec4adb6c8
  at implementation 8ffde0132c1b9af4d63a1af8754bb99375da0879b05614040fbc38fb7025c67b
  ended incomplete as intended with 94/96 new results, 274 attempts,
  four invalid replies and USD 0.1119459. The journal does not retain the
  rejected response body, so its specific error is unknown.
- A separate registered whole-record selection trial attaches the actual
  source, leaving unstated subject and date empty. An initial launcher
  with missing path variables stopped before dispatch. The corrected
  reader-history-recovered-1 run cae1c493c5545c6557a93029fb038b024f39272b59938faee593e3049d1c73b4
  at implementation 677b866be1273ab2af5e61edb1bc409e12314bb5132e6f1948ea8bc9dd98fe91
  reproduced every successful seal. Only the two timeline-dependent
  warranty results were new. Seven calls, USD 0.0027256. Together 281
  attempts, 277 accepted, USD 0.1146715, 698.127 provider seconds, no
  unknown charges. No active calls. The control was previously paid.
- Rechecked 126 unchanged seals, all original quote offsets and the shared
  timeline. Grading SHA-256 30683e7ad8c1a1074bbb643b45ad3218bb9e5a18774f52fceef8e5e085856bf4.
  The local Reader-evidence-trials.html records provisional judgments and
  all original answers. Independent assessment is still pending.

```sh
MEMORII_EVAL_POSTGRES=1 python -W error -m pytest -q -p no:cacheprovider --tb=short memorii/tests/unit/core/test_message_search.py memorii/tests/unit/core/test_message_projections.py memorii/tests/unit/core/test_retrieval_planner.py evals/source_extraction/evidence_reading evals/source_extraction/evidence_labeling evals/source_extraction/grounded_reader evals/source_extraction/vineyard_replay evals/source_extraction/test_evidence_holdout.py
```

185 passed under pytest 9.2.0, including local Postgres. After a test-only
type narrowing, the 16 relevant tests passed again. Targeted Pyright passed
including the isolated DuckDB dependency for the inventory. Diff check
passed. Ruff 0.17.6 still flags the pre-existing response-type ValueError
(TRY004) in transport.py, reproduced from the base revision.

## Review and outcome

The targeted reader_preflight reviewer found no Level 1 P1/P2 issue.
Confirmed P3 follow-up on nonempty cue integration and added a journal
regression. Targeted locator review identified a P3 reporting risk. Parent
receipt reads now have an explicit offline field. No open required actions.
No supported deployment, CI or host claim. Separate external data files and
checksums are documented in the [holdout protocol](../../../evals/source_extraction/evidence_holdout.md).
Only the workplace question index is local. The external corpora are unscored.

| Arm | Provisional answer | Answer with all references | Hits / cited | All required | Exact sets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Saved control | 21 | 13 | 77/120 | 17 | 3 |
| Minimal | 19 | 8 | 71/102 | 13 | 5 |
| Timeline | 21 | 13 | 79/126 | 18 | 5 |
| Combined | 22 | 9 | 76/103 | 14 | 7 |

All rows have 98 required source occurrences. Excluding the recovered
question from all four arms gives 12, 7, 12 and 8 correct answers with
all references. The combined result counts one date recovered only in an
explanation as correct content, without citation credit for that date.
Retain the original baseline. Full paired results measure these specific
development questions, without a claim of transfer or statistical significance.

remaining_validated_p1_p2: []

## Next action

None. Level 1 experiment complete.
