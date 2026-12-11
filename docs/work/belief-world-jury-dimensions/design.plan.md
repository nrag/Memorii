# Audit the dimensions of the world jury

- Work type: design
- Delivery fidelity: 1, local synthetic direct-class evaluation
- Status: design review complete
- Parent: [World jury implementation](../belief-world-jury/implementation.plan.md)
- Canonical design: [Jury dimensions](../../design/belief_world_jury_dimensions.md)

## Problem and baseline

The user wants the right dimensions identified before tuning and paying for
independent judges. This review checks what a memory evaluation must
distinguish. The eight implemented world dimensions are the baseline.
The governing [world replay](../../design/belief_extractor_world_evals.md),
[decision](../../design/belief_extractor_incident_graphs.md) and
[extractor](../../design/entity_extraction_pipeline.md) contracts define
the visible evidence and the evaluation target. The existing product,
prompts, calibration labels, and reports are immutable inputs to this design.

Base checkout is `extraction_evals`, commit
`5397b2f49f72cfb5eec845d3c78bd3b5767834de` plus the evaluated local files.
Existing jury design SHA-256
`98ead5fb972eb24c6d406e93f99a65a76f18b70646f84b2e77254dfd1a8369e9`,
projection `f0066a8280e4fa0b08ccc4de8aeb5dac13354d93a08083b43b7afe3580992a0c`,
rubrics `4f1e1039627ffe82a67a116f8b51d98cb731e9c53fd608d20c5a6ad9654d1cc2`.
The launcher dispatches one scope-filtered candidate/evidence packet per
selected case and dimension to each of three non-OpenAI judges. Shape
validation lives in the existing panel/case loader and persisted JSON report.

## Requirements and verification

| ID | Requirement and source | Acceptance | Status |
| --- | --- | --- | --- |
| JDM-01 | Distinguish material memory failures that warrant different fixes. User's dimension review and typed extractor. | Demonstrate a one-defect counterexample for each dimension and cross-check neighboring rubrics. | Specified |
| JDM-02 | Cover long-lived business memory and missing-history dependence. World replay and incident design. | Include cold, carried-forward, contradicted/corrected, and evidence-removal cases with fixed trigger and language. | Specified |
| JDM-03 | Preserve exactly grounded, scoped and time-bound authority. Memorii rules and current jury design. | Future/foreign/copy/invalid target mutations fail deterministic or projection checks and cannot be rescued by consensus. | Specified |
| JDM-04 | Use useful non-OpenAI jury disagreement and separate evaluation from tuning. User's prior jury requirements. | Three distinct models with per-dimension prompts, blind independently reviewed calibration, language/label coverage, and no pooled single score. | Specified |
| JDM-05 | Keep current reports comparable under known semantics and truthful about unavailable views. Existing CLI/report behavior. | Explicit revised profile, fixture/packet and prompt versioning, no silent rescoring of legacy output. | Specified |

## Alternatives and delivery

Keeping the original eight preserves cost and existing labels but conflates
wrong dates with wrong commitments, and opposing evidence with unsupported
inference. Breaking every property into a new judge dimension would create
many sparse and duplicative votes. Use ten semantic judgments with distinct
failure signals. Treat source scope, temporal receipt, and authorized
provenance as deterministic. Language and history length are reporting
slices. Cross-episode dependence is a required paired case family.

The design changes only the quality contract for the local evaluator.
Production extraction, solver or execution graphs, writes, and release gates
are outside this operation. The existing optional local CLI and report
remain the comparison surface. The revised profile can be selected and
rolled back locally. Missing or partial packets can never invent evidence.
Retain bounded payloads and preflight counts for provider cost. A partial
panel cannot turn an absent judgment into a pass.

## Identity and authority ledger

The canonical design file uses a behavioral name. Existing resources are
`run_belief_world_jury.py`, `jury_inputs.py`, `jury.py`,
`jury_prompts.json`, and the labeled training/calibration files. The future
profile identifies its behavioral dimensions, packet compatibility, and
report version independently of this plan. Any implementation must audit the
CLI selectors, prompt and fixture keys, closed dimension schema, report
manifest, validation identity, and tests field by field. Reject planning
IDs in each executable selector, label and report profile field while
accepting valid protocol versions and literal fixture IDs. This design
creates no executable or persisted production identity.

The saved report and public catalog create a scope-bound projection. The
versioned dimension profile selects the allowed report cut and actual
candidate fields. The judge votes remain downstream of that projection.
Independent local labels and source-contract checks annotate quality and
never grant authority to the projection, judge, graph, or actor.

## Feasibility experiment

Loaded the report `/private/tmp/memorii-world-evals-controlled.json` through
the existing installed-package `belief_worlds.jury_inputs.world_cases`
entry point. It emitted 48 packets. For each language, removing the
actual admitted effect of Larkspur's equivalent-schedule matched branch,
then separately removing all findings in the replay-ablation decision,
changed zero packets. Removing actual current propositions changed only
Larkspur's incremental-update packet for the mutated language. This
discriminates an implemented endpoint score from the proposed paired
transition and decision probes. This was an input-sensitivity experiment
and made no hosted calls.

The independent cohort also replaced the premise IDs on Meridian's completed
work inference with missing, wrong-occurrence and foreign IDs. With rule and
quotes held fixed, all current packets were identical in both languages.
The current packet has exactly the missing link that the proposed bounded
inference dimension must require. Both experiments tested deterministic
projection, without inferring judge accuracy.

## Review reconciliation

The specification, correctness and test reviewers inspected
`9fd6389257358994bcc2f088fb65ddb4ff9db2043f6fd733eb5658f730526192`.
The coordinator confirmed three required changes and consolidated duplicates.

| Finding | Classification | Resolution in the revised design |
| --- | --- | --- |
| A successful operational authorization cannot be represented by the current read-only decision producer. | P2 / changes_required / feasibility | The positive example is a sourced verification step for the right actor. Operational authorization stays outside this evaluator. |
| Unbound inference premises can yield the same visible packet. | P2 / changes_required / verification | Require typed rule, exact scoped and applicable premise links and occurrence facts. Add independently fail-closed premise mutations before the jury judgment. |
| Material proposal coverage conflates lack of admission with omission. | P2 / changes_required / verification | Report proposal, qualification and admission stages separately and keep the five material outcome causes distinguishable. |
| Reporting leaves unavailable and valid absence ambiguous. | Not applicable / changes_required / evaluation contract | Pin denominators and the three-seat consensus rule. Use a bound checkpoint to support justified absence. Distinguish incompatible reports from a missing view in a compatible report. |

The revised whole-design candidate SHA-256 is
`09076846f73c4a481c4c84552f204283b1f0ad6620eea89d1477151db9c11005`.

## Final review

The specification, correctness and test reviewers independently inspected
the exact revised design and confirmed no remaining validated P1/P2 or
blocking conformance findings. The independent requirements reconstruction
matched the five ledger rows. The coordinator also reproduced unchanged
packets after invalid premise mutations in both languages and verified all
ten dimensions, documentation links and whitespace.

The disposition covers the Level 1 design. The current executable matrix
is the eight-dimension baseline. The ten-dimension projection, prompts,
label sets, tests and hosted calibration are future implementation evidence.
