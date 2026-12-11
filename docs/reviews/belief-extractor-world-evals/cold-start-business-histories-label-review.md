# Design Review: Cold-start business world histories

## Review Metadata

- Review ID: cold-start-business-histories-label-review
- Review mode: full, Level 1, direct class and in-memory fixtures
- Review outcome: Changes required
- Canonical design: docs/design/belief_extractor_world_evals.md
- Canonical design SHA-256: 2d473a6b109c6b875e0c8def57e25c22a9db7f0f2f4cc6497d643362a0357a11
- World catalog SHA-256: 1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7
- Cold-start histories SHA-256: 1c01ee1555bada289cbdf4c903e5888363edf6500a46506c5c3addc2d66e4650
- Design WorkPlan SHA-256 before closeout: c673a90719b55fb5fdebcc272a04231d9c8d557e21781549bec99e7a51be754c
- Controlled probe SHA-256: a3682053d47279d4232c95162cfd62321d03460fbd7f51fbe42f3b5b3f1768f0
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with the recorded local extractor file pins
- Review date: 2026-12-06 Pacific
- Reviewers: cold_start_spec_auditor, cold_start_correctness_reviewer, cold_start_test_reviewer
- Included scope: dated bilingual evidence for reconstructing each world, cold-to-warm checkpoints, preserved incident contrasts, and controlled feasibility
- Excluded scope: a production data path, actual full world runner, scored model quality, storage, agents and release

## Executive Assessment

All changes from the initial review resolve the original findings. The newly added profile crosswalk includes wording broader than a few of the actual cited source rows. Correct the crosswalk contract without changing the underlying work or history.

## Governing Sources

[World eval contract](../../design/belief_extractor_world_evals.md),
[world catalog](../../design/belief_extractor_worlds.md),
[cold-start histories](../../design/belief_extractor_world_histories.md),
[design evidence](../../work/belief-world-cold-start/design.plan.md),
[entity extractor contract](../../design/entity_extraction_pipeline.md),
[event timing](../../design/event_model.md),
[oracle separation](../../design/latent_graph_simulator.md), and
the [previous connected-world design approval](connected-business-worlds-approval.md).
The preceding approval remains bound to its own source digests.

## Independently Reconstructed Requirements

| Requirement | Input | Acceptance test | Evidence | Status |
| --- | --- | --- | --- | --- |
| BWH-01 Establish the companies through messages | User | Cold team and business parameters have traceable delivery, prior work, operating constraints and scoped employee evidence | Dated bilingual source tables and staff checkpoints | Requires bounded locator clarification |
| BWH-02 Prove actual use of early evidence | User and parent eval | Ground before cases, score checkpoints, then require create versus attach against actual earlier state | Controlled narrow class witness, broader replay specified | Satisfied at design fidelity |
| BWH-03 Preserve original incident and split boundary | Prior approved design | Prior incident source bytes stay fixed; earlier messages cannot leak the held incident identity, approval or date | Corpus and literal row preservation checks, receiver and scope review | Satisfied at design fidelity |
| BWH-04 Preserve evidence, time, uncertainty and scope | Extractor and simulator contracts | Bounded practices, preference revision, unsupported candidate and intentionally hidden facts are separately judged | EN/ES evidence-source review and proposed mutations | Satisfied at design fidelity after prior revision |

## Contract And Evidence Boundaries

The human-authored company profiles and expected score labels remain
private. Delivered source text and separately typed authority are inputs
to evaluation. The read-only class proposes changes. The full fixture
consumer and scorer remain implementation work. Profiles, persona
labels, reports and prior-run state supply no graph seed.

## Confirmed Findings

### DREV-003: Profile locator glosses can be mistaken for first-source evidence

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Scoring conformance, tier 1 verification
- Affected scenario and prevalence evidence: The staff-profile matrix is a common authoring aid for all three cold histories.
- Design location: The profile evidence crosswalk in the frozen cold-start histories.
- Governing source or requirement: BWH-01 and BWH-04 use the first sufficient literal source and bound its context.
- Expected behavior: The scorer derives exact allowed semantics from the indicated delivery.
- Design behavior: Several loose glosses attribute exclusivity, call brevity, serial-to-label matching or any inspection result to more restricted original clauses.
- Evidence: All reviewers compared the actual text. The April Jules introduction conditions calls without making them exclusive; May does. Rosa requires clearance. Alex's serial documentation and label check are distinct actions.
- Impact: A grader could demand premature, broader or factually incorrect claims.
- Root invariant or contract boundary: An evidence locator cannot itself be a scoring rule or supply an interpretation beyond the referenced source.
- Equivalence class and adjacent bypasses inspected: Source time, optional versus exclusive channels, condition versus any result, relation endpoints, subject-specific scope and internal versus official record.
- Positive behavior that must remain valid: Keep the per-person evidence map and all three cold checkpoints.
- Recommended invariant-level resolution: Use locator fields with chronological refinement refs and no paraphrased gold added by the matrix. Point the exact label author to source bytes and provenance.
- Verification needed: Audit every locator for date, speaker and metric family, and verify the underlying controlled source and prior-incident claims.
- Evidence maturity affected: Authoring conformance and later scorer fidelity.

## Requirements Coverage

The longer history precedes the unchanged incident notes. It gives
three pre-incident evidence checkpoints per company and preserves a
split at family level. Prior work exercises premise and scope
precision, while later stories expose distinct claims and state
changes. Exact compiled offsets and typed gold labels are subsequent
evidence, with unsupported facts visible as candidates and intended
admissions missed.

## Architecture And Feasibility

The existing direct class is reachable in the local controlled SDK
harness. A diagnostic starts with an empty typed reader and projects
one actual qualified result into a tiny follow-up reader. That
projection can establish local evidence reuse for two exact authored
messages per world and language. It does not implement full world
replay, source clock, admission, scope or scorer behavior.

## Failure, Security, And Operations

Confounded or altered prior evidence, copied origins, withheld identities,
source ordering, scope, unsupported predicates, hidden-story leakage
and wrong-episode transfer remain separate checks. No production change
or migration is part of this work.

## Verification And Evidence Maturity

- Authored timeline rows have exact EN/ES message text and a private
  evidence annotation. All existing incident message bytes were preserved.
- The controlled T-11, L-5 and T-29 pairs produced qualified add,
  exact-version attachment with two independent origins, and a fresh
  add with the first message omitted, in English and Spanish.
- The existing incident witness reproduced and the existing direct
  belief extractor suite passed 124 tests.
- Full cold replay and broader profile quality remain specified.
  Running the same existing class independently establishes repeatability.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Known story enters input | Copying authored cast or private gold into graph | Unjustified cold-start success | No graph seed, split authority, hidden-profile mutation | Future compiler proof | Specified |
| Held incident leaks into setup | Broader prefix already admits the exact changed task, role or identity | Confounded old/new comparison | Preserve source roster and required preflight | Subject to actual replay | Specified |
| Rich facts remain unsupported | Current qualification pack has limited predicate coverage | Intended admission not achieved | Report candidate, qualified outcome and missed intended effect separately | Current capability limitation | Recorded |

## Rejected Or Consolidated Findings

Equivalent gaps are grouped by their evidence boundary. A need for
native model quality or a full production store does not establish
a defect in the Level 1 authoring contract.

## Required Changes Before Approval

Make the matrix strictly locators. Clarify the nearby internal inspection-record wording that could be mistaken for official record editing, then verify the delta.

## Non-Blocking Follow-Ups

Full typed replay and model accuracy require separate later evidence.

## Final Outcome

Changes required on the identified Level 1 freeze.

## Review Limitations

Controlled replay still covers a narrow evidence-bearing two-source slice per language and company.
