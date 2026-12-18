# Paired decisions on identical evidence

- Work ID: decision-checks
- Work type: investigation
- Delivery fidelity: Level 1, disposable direct-class experiment
- Status: complete
- Coordinator: main thread
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: reader-checks.plan.md
- Related WorkPlans: state-focus.plan.md
- Canonical inputs: reader-live.1gf1dndd, docs/design/retrieval_first_memory.md
- Expected outputs: local replay, paired reader comparison and live command

## Objective and completion contract

Measure three interventions on 18 harder histories. Freeze the QV arm
of the previous run (A+B+D+E+Q+V), the six originals, the knowledge cut,
Luna transport and strict scorer. Check all eight subsets, sharing each
identical request once. Run saved data first and exercise transport and
resume without calling a provider. Live quality belongs to a user-run trial.

## Scope and invariants

Only synthetic reader experiments under evals/source_extraction. No Hermes,
production binding, migration, release evidence, new retrieval or durable
state. The spec, retrieval-first design (Answering and acting), temporal
retrieval and prompt contracts govern. Keep eligibility separate from truth.
Do not send expected outcomes, proof sets, case names or track to Luna.
Validate evidence before any intervention and retain the control on rejection.
Freeze predictions before scoring. Keep incomplete cohorts ungraded.

## Identity and baseline

Extraction checkout c0d837c4. Initial manifest of 330 unrelated local files
2641dbd9e83b33cf5ffa039b4c0142353a3f576b5ca83630f52a9b033cfa2561.
Reader seal f83ac0a9a7a9c7aeaac00fbc05b4008b8f4919ac29fa0d8bd473886a53716d7c.
Pin only the 18 QV predictions and their original 49 receipts. The two
failed temporal bindings in that run play no part in this control.

## Experiments and verification

| Change | Question | Verification |
| --- | --- | --- |
| T | Can choosing among precomputed pairs activate clock arithmetic? | Validate claim and pair coverage, offsets, exact event, deadline and links. |
| I | Can replaying reference changes recover a current state and its sources? | Check chronological links, exclusions, continuity and source retention. |
| J | Can independent proof tests separate denial from missing evidence? | Check the three-way truth table, same sources and competing proposals. |
| All | Are gains attributable to the same inputs? | Reproduce QV, freeze new inputs, compare paired gains, losses, costs and rejections. |

## Progress and evidence

2026-12-17. Found both explicit clock pairs in the prior run. Luna submitted
empty lists twice. QV returned 37/42 correct and 36/42 grounded. Use
complete decisions for each option, including explicit reasons for abstention.
The budget is one controlled matrix plus focused regressions. Production
integration and generalization to other histories remain outside scope.

2026-12-17. Reproduced the control from saved outputs before new generation.
The independent T, I and J prompts request 2, 18 and 18 packets. Share
each response in all arms that use it. On incompatible changes retain the
control. Do not combine fragments of separate proposed proofs. The replay
scored the control and the 16 histories without clock pairs in T. The
remaining 110 cells need new semantic replies.

2026-12-17. All ten focused checks passed in staging. The controlled
transport exercised the whole matrix, retry accounting and resume with
no new live scores. Ruff and Pyright passed.

## Verification and outcome

2026-12-17. Verified the direct launcher from outside the checkout.
The saved control matched the QV judgments, sources, attempts and histories
individually in reader-live.1gf1dndd/comparison.json. No new provider
calls. The time parser produced differences of -60 and +60 seconds on
the two eligible histories. Semantic applicability is still unmeasured.
The controlled comparison completed all 144 cells and 336 judgments with
one simulated interruption. It proves sharing and recovery only.

Use `bash evals/source_extraction/run_decision_checks.sh` to reproduce the
offline comparison. The user can add `--live` for the separate live measurement.
New semantic scores, generalization and production integration are outside
this local verification. The prior reader remains independently runnable.

- Offline report `/private/tmp/memorii-vineyard-replay/decisions-qv-offline.puc19_mf/comparison.json`
- Seal `2a2d81942db17f21a21b5ba743182246977fe54b8ad9180d5112ddb36e1d17f9`
- Base revision `c0d837c4f81973146e6bf2fc5422f73e6856c8c7` with local prototype
- Tested files digest `d37b7afb2f7e2b517f3707e17f44798f3eef1dfcdf71299c6547c19e751bf9e9` for decision_checks and its launcher
- Bash syntax, Ruff lint and format, Pyright and warnings-as-errors pytest passed
- 112 tests and 58 subtests passed across the prototype and adjacent suites
- 330 pre-existing file hashes matched the initial manifest
- remaining_validated_p1_p2: []
- remaining_blocks_approval: []
- remaining_changes_required: []
