# Isolated Luna stage tuning

- Work type: implementation
- Delivery fidelity: Level 1, direct evaluation prototype
- Status: both isolated comparisons verified offline; live measurement pending
- Base: `592a0c26` with local extraction changes
- Parent: [Direct Luna comparison](luna-workflow-comparison.implementation.plan.md)

## Scope and acceptance

The mention comparison uses a new frozen bilingual corpus. It sends the same
unlabeled sources to the reference and candidate mention prompts and measures
span and type matches with the existing graph representation. Each result
persists the source-bound catalogue with note identity and prompt fingerprints.

The assertion comparison loads a caller-selected catalogue arm and revalidates
its notes, source coordinates, and occurrences before dispatch. It sends the
same catalogue and source text to both assertion prompts. No mention dispatch
runs during assertion comparison. Both outputs use the existing source binder
and graph scorer. Invalid records fail closed and unavailable inputs are
reported for both arms. Per-language results include coverage, rejections,
elapsed time, and actual attempts.

The previous stage prompts, frozen one-call persona baseline, established
corpora, graph scorer, and production runtime remain controls. The new assets
are evaluation-only. No Hermes execution or live provider dispatch is part of
implementation verification.

## Ownership and validation

- One writer owns the stage experiment transport and direct runner. A second
  writer owns new prompt assets. An independent corpus writer owns the labeled
  English and Spanish source pairs. The coordinator owns shell wiring,
  catalogue-to-result smoke verification, documentation, and evidence.
- Controlled tests must prove disjoint provider calls by stage, identical
  assertion inputs across both arms, safe rejection of mismatched catalogue
  or corpus, consistent scoring, and preservation of the full direct runner.
- Live measurements on the fresh notes belong to the operator.

## Implementation and evidence

- `compare-mentions` runs the prior dedicated prompt and the new candidate
  against the same source text. `compare-assertions` verifies the selected
  source-bound catalogue, mode, model, corpus, note selection, and capsule
  digest before dispatch. Both assertion variants receive the same serialized
  per-note payload. Upstream rejections stay visible and gate full-graph
  exactness while assertion-only metrics remain separately available.
- `stage-isolation-v1` contains six graph-first English and Spanish pairs.
  Its 12 notes freeze under digest
  `eb3c548ad8f90e9dcf60e4b3a1d31340d96a38750f8bfd606550bb4e9413b1fd`.
  Both prompt sets and both old corpus data and production demonstrations are
  checked for source or sentence overlap. Both candidate output schemas match
  their reference schemas. The prior persona control still records
  `a7571e28…` and `9b2268f8…`.
- The final source-tree selection of direct, staged, persona, and scorer
  tests passed 43 checks with warnings as errors. The shell syntax, controlled
  Docker argument wiring, Ruff, corpus materialization, and diff checks passed.
- The installed-wheel rehearsal in offline Docker counted 24 controlled
  mention attempts and 24 controlled assertion attempts. All 12 notes used
  byte-identical assertion input across the two arms and no mention dispatch
  occurred during replay. Reports are under
  `/private/tmp/memorii-luna-stage-isolation-offline.DmQ8xf/installed-final/`.
- The independent Level 1 review found no actionable issues after checking
  both replay choices, old control fingerprints, and rejection-before-dispatch
  on tampered or mismatched inputs. `remaining_validated_p1_p2: []`.

## Next action

Use the operator's Stage 1 live report to select a verified catalogue, then
score both Stage 2 prompts on that identical input. Hermes remains deferred.
