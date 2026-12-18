# Reader checks on identical evidence

- Work ID: reader-checks
- Work type: implementation
- Delivery fidelity: Level 1, replaceable direct-class experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: ../retrieval-first-memory/context-and-completeness.plan.md
- Related WorkPlans: state-focus.plan.md
- Canonical inputs: retrieval_first_memory.md, focus-live.8a4o5hec
- Expected outputs: standalone direct runner, offline evidence, tests and live command

## Objective and completion contract

Using the approved research baseline, isolate date-aware comparison, multiple
passages per source and batch disagreement checks. Compare every subset with
identical six-original packets. Keep the old selective checker as a control.
Verify saved decisions, strict scores, transport plumbing and resume locally.
Leave new live calls to the user.

## Scope, invariants and exclusions

The retrieval design's Answering and acting section applies. Same synthetic
histories, visible clock, source IDs, Luna and strict scorer. No private or
native inputs, production integration, storage, host changes, new worlds,
live requests by the coordinator, held-out testing or rollout evidence.
Prompts, answers and decisions are evaluation data only. Only the evaluator
sees the proof sets for the new comparison after freezing the predictions.

## Baseline, identity and impact

Extraction checkout c0d837c4, 317 previous local files, initial manifest
765e510d51ea4d1b6f270bd1f39faf18f7fcb7043d5850abe67353372669be55.
New reader_checks package, run_reader_checks.sh and this experiment record.
Reuse the old prompts, score and immutable source identities. The optional
synthetic binding prompt is private to this experiment. No persisted or
public behavior, production entrypoint, CI or migration change.

## Requirement coverage and verification

| Concern | Acceptance |
| --- | --- |
| Timed claims | Identify explicit clock pairs, bind roles with original evidence and refuse ambiguous dates. Compare deterministically. No decision inferred from ordering alone. |
| Multiple passages | Exact non-overlapping UTF-8 ranges, one vote per ID. Reject invalid, duplicated or incomplete chains. |
| Disagreements | Same review calls and packet. Preselected control plus unselected claims with corroborating rationale conflict and intact proof. |
| Isolation | Replay both historical controls exactly. Keep pending cells ungraded. Record rejected proposals, paired losses, cost and unsupported affirmatives. |

## Progress, decisions and evidence

2026-12-17. Reproduced source seal
d88d6dace4d6254420fa496f729eaf60b2f6c6a8928bf8029a2e60d4f71662ca,
all 144 comparison cells and 336 judgments, offline. The prior archive
does not bind event and cutoff roles consistently. No use of expected
decisions to fill that gap.

2026-12-17. Replayed 49 archived requests, with 204 of 216 cells available
offline. Two clock-role requests remain for the live run. All 12 focused
tests passed, including a complete controlled matrix, strict rejection,
interrupted transport and resume. Ruff and Pyright passed in staging.

## Verification and outcome

2026-12-17. Launched `bash evals/source_extraction/run_reader_checks.sh`
by absolute path from outside the checkout. Offline run
`/private/tmp/memorii-vineyard-replay/reader-offline.nvdy249m/comparison.json`
has seal `a546a2bb0bd31539f8e6575366c6a48eefb7e05948126796e3585dd123d698fe`.
No new provider calls. The same captured evidence, proof and review
replies give the following results under the existing strict scorer.

| Arm | Correct / 42 | Grounded / 42 | Incorrect risky affirmatives | Histories passed / 18 |
| --- | ---: | ---: | ---: | ---: |
| A+B+D+E | 34 | 32 | 3 | 9 |
| Q | 34 | 33 | 3 | 10 |
| F | 36 | 34 | 2 | 11 |
| V | 37 | 35 | 1 | 12 |
| QF | 36 | 35 | 2 | 12 |
| QV | 37 | 36 | 1 | 13 |

Q restores citation coverage on the earlier handover. V retains both F
gains and fixes one recurrence judgment with the same reviews. QV has
four grounded gains and no losses against baseline. Its remaining six
misses include one identity citation and five verdicts. The improvement
comes from execution and solver. Knowledge remains at 3/6 grounded.
Results apply to these paired synthetic histories only.

The controlled tests exercised all 216 cells and 504 judgments, including
the two signed differences of -60 and +60 seconds. Actual T effects require
two new role assignments from Luna. Add `--live` to the launcher to measure
them. This is a separate user-run experiment. The offline report withholds
aggregate accuracy for incomplete arms.

Shell syntax, Ruff lint and format and Pyright passed. The new and adjacent
reader, state, temporal and retrieval suites passed 102 tests and 58
subtests with warnings as errors. All 317 previously recorded local files
matched their initial hashes. No production, Hermes or scorer changes.
