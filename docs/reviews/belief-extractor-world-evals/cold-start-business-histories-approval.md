# Design Review: Cold-start business world histories

## Review Metadata

- Review ID: cold-start-business-histories-approval
- Review mode: full with final bounded delta, Level 1, direct class and in-memory fixtures
- Review outcome: Approved
- Canonical design: docs/design/belief_extractor_world_evals.md
- Canonical design SHA-256: 2d473a6b109c6b875e0c8def57e25c22a9db7f0f2f4cc6497d643362a0357a11
- World catalog SHA-256: 1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7
- Cold-start histories SHA-256: b56eccfbdf1c8158afef33aa70ea59a5957123bc65c3e1696d068188858c11ca
- Design WorkPlan SHA-256 before closeout: f0ebe5c6844d9115c12d97fe5cd183b0216e517b07e6f9af2b94945c64da1213
- Controlled probe SHA-256: a3682053d47279d4232c95162cfd62321d03460fbd7f51fbe42f3b5b3f1768f0
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with the recorded local extractor file pins
- Review date: 2026-12-06 Pacific
- Reviewers: cold_start_spec_auditor, cold_start_correctness_reviewer, cold_start_test_reviewer
- Included scope: dated bilingual evidence for reconstructing each world, cold-to-warm checkpoints, preserved incident contrasts, and controlled feasibility
- Excluded scope: a production data path, actual full world runner, scored model quality, storage, agents and release

## Executive Assessment

The three independent reviewers approve the revised authored histories and Level 1 design after a fresh full review and the final bounded source-locator delta. Each business now has 31 added bilingual pre-incident delivery pairs. Mainline counts are 46 for Meridian, 43 for Larkspur and 42 for Harborlight per language, with one separate Harborlight companion pair.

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
| BWH-01 Establish the companies through messages | User | Cold team and business parameters have traceable delivery, prior work, operating constraints and scoped employee evidence | Dated bilingual source tables and staff checkpoints | Satisfied at design fidelity |
| BWH-02 Prove actual use of early evidence | User and parent eval | Ground before cases, score checkpoints, then require create versus attach against actual earlier state | Controlled narrow class witness, broader replay specified | Satisfied at design fidelity, sampled class witness |
| BWH-03 Preserve original incident and split boundary | Prior approved design | Prior incident source bytes stay fixed; earlier messages cannot leak the held incident identity, approval or date | Corpus and literal row preservation checks, receiver and scope review | Satisfied at design fidelity |
| BWH-04 Preserve evidence, time, uncertainty and scope | Extractor and simulator contracts | Bounded practices, preference revision, unsupported candidate and intentionally hidden facts are separately judged | EN/ES evidence-source review and proposed mutations | Satisfied at design fidelity |

## Contract And Evidence Boundaries

The human-authored company profiles and expected score labels remain
private. Delivered source text and separately typed authority are inputs
to evaluation. The read-only class proposes changes. The full fixture
consumer and scorer remain implementation work. Profiles, persona
labels, reports and prior-run state supply no graph seed.

## Confirmed Findings

The [initial review](cold-start-business-histories-readiness.md) and
[profile-locator review](cold-start-business-histories-label-review.md)
preserve the exact earlier freezes. The final review confirmed these
resolutions.

| Finding | Verified resolution |
| --- | --- |
| DREV-001 | Paired messages preserve the ticket and delay conditions, buyer decision and product, permit log and access confirmation. English and Spanish use the same actionable meaning while remaining independently phrased. |
| DREV-002 | A direct Juneberry buyer message precedes the quoted June-v1 forward. The forward includes the exact original text in each language. The compiled host must attest the exact upstream source before counting it as the original occurrence; without that binding it is contextual. No path extends the approval to June-v2 or Cedar. |
| DREV-003 | The profile matrix provides only literal source locators. All 45 cells resolve to actual authored messages (32 distinct deliveries). It no longer supplies paraphrases or temporal qualifiers for the scorer. Internal inspection-log wording names its actual record owner. |

The E-28 clarification separates the named dispatcher profile from the
stable identified endpoint. Reversing only the new introduction and
that non-message clarification recovers the exact prior catalog hash.
The original 38 mainline and one companion incident pairs are unchanged.

No changes-required findings remain at this fidelity.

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

None on the identified Level 1 freeze.

## Non-Blocking Follow-Ups

Compile the typed source roster, finalize exact evidence offsets and gold labels, and verify whole cold replay and scoped admissions. Measure actual Luna and Stanza separately. Predicate coverage for richer parameters remains a separate implementation evidence question.

## Final Outcome

Approved on the identified Level 1 freeze.

## Review Limitations

Controlled feasibility covers a two-source slice per world and language with a manual typed projection, plus exact preserved incident controls. No whole-history compiled replay, chronological fixture tests, live model quality or production behavior is claimed.
