# Design Review: Cold-start business world histories

## Review Metadata

- Review ID: cold-start-business-histories-readiness
- Review mode: full, Level 1, direct class and in-memory fixtures
- Review outcome: Changes required
- Canonical design: docs/design/belief_extractor_world_evals.md
- Canonical design SHA-256: 2d473a6b109c6b875e0c8def57e25c22a9db7f0f2f4cc6497d643362a0357a11
- World catalog SHA-256: 57c50a3d7533893f9870c94afb0bc5b9cc266d8f65405d03aee41f5a8ff271cd
- Cold-start histories SHA-256: ea9bd7d85bb5ee2e9147129682859f9a5536cefcfaa0ab85b018ca451b711e33
- Design WorkPlan SHA-256 before closeout: 605643e013a5eecb6a94126507aeebfa9f7b92eacf8300ea3f24f22dfd7068ba
- Controlled probe SHA-256: a3682053d47279d4232c95162cfd62321d03460fbd7f51fbe42f3b5b3f1768f0
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with the recorded local extractor file pins
- Review date: 2026-12-06 Pacific
- Reviewers: cold_start_spec_auditor, cold_start_correctness_reviewer, cold_start_test_reviewer
- Included scope: dated bilingual evidence for reconstructing each world, cold-to-warm checkpoints, preserved incident contrasts, and controlled feasibility
- Excluded scope: a production data path, actual full world runner, scored model quality, storage, agents and release

## Executive Assessment

The expanded histories address the user's breadth concern and the six narrow cold probes passed. The initial full independent review confirmed two conformance findings in bilingual source alignment and the Larkspur copied approval chain. The scoped profile-versus-staff-code assertion also merits explicit clarification.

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
| BWH-01 Establish the companies through messages | User | Cold team and business parameters have traceable delivery, prior work, operating constraints and scoped employee evidence | Dated bilingual source tables and staff checkpoints | Changes required |
| BWH-02 Prove actual use of early evidence | User and parent eval | Ground before cases, score checkpoints, then require create versus attach against actual earlier state | Controlled narrow class witness, broader replay specified | Specified and locally sampled |
| BWH-03 Preserve original incident and split boundary | Prior approved design | Prior incident source bytes stay fixed; earlier messages cannot leak the held incident identity, approval or date | Corpus and literal row preservation checks, receiver and scope review | Specified |
| BWH-04 Preserve evidence, time, uncertainty and scope | Extractor and simulator contracts | Bounded practices, preference revision, unsupported candidate and intentionally hidden facts are separately judged | EN/ES evidence-source review and proposed mutations | Changes required |

## Contract And Evidence Boundaries

The human-authored company profiles and expected score labels remain
private. Delivered source text and separately typed authority are inputs
to evaluation. The read-only class proposes changes. The full fixture
consumer and scorer remain implementation work. Profiles, persona
labels, reports and prior-run state supply no graph seed.

## Confirmed Findings

### DREV-001: Bilingual sources vary a business or authority claim

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Authored source parity, tier 1 usability and verification
- Affected scenario and prevalence evidence: The new world histories are the initial two-language benchmark for all three companies.
- Design location: Cold-start histories, Jules intro/retro, Omar intro, June-v2 review, Priya intro, and Harborlight access sources.
- Governing source or requirement: BWH-01 and BWH-04 require exact evidence for scoped cold parameters and equivalent observable facts across the realizations.
- Expected behavior: Independent natural wording may vary while the channel, operational state and authority stay equivalent.
- Design behavior: Several rows omit a prescribed ticket channel, change buyer decisions into purchase decisions, mix sleeves and cartons, imply a government register for a private log, or change access confirmation into broad power to authorize entry.
- Evidence: The reviewers compared the exact source cells. Each distinction changes a target claim, persisted context or incorrect authority inference.
- Impact: A language-specific source fact could fail a shared gold label or accidentally appear to authorize another effect.
- Root invariant or contract boundary: Compare evidence for the same world truth, scope and modality between paired realizations.
- Equivalence class and adjacent bypasses inspected: Role statements, communication channel, product reference, decision ownership, internal versus external records, and access state versus authority.
- Positive behavior that must remain valid: Keep natural EN and ES expressions, company scope and the qualified launch controls.
- Recommended invariant-level resolution: Align exact wordings for each actionable field and explicitly trace each employee to first visible role, channel and criterion evidence.
- Verification needed: Review the revised rows and keep incident sources byte-identical.
- Evidence maturity affected: Authored truth and design coverage.

### DREV-002: A report of a forward lacks the actual linked original

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Evidence authority, tier 2 reliability
- Affected scenario and prevalence evidence: One mainline artwork revision in Larkspur's cold prehistory.
- Design location: Larkspur June-v1 relay and June-v2 buyer approval rows.
- Governing source or requirement: BWH-04, the author/runtime split, and the extractor's attested prior origin contract.
- Expected behavior: An original buyer decision and an attested copy use exact source evidence and one independent origin. A report without those prerequisites remains contextual.
- Design behavior: Omar's original statement describes forwarding. The corpus contains no original June-v1 buyer message or quoted source bytes, yet the label offers forward lineage.
- Evidence: The reviewed source text and row order contain only reported approval before the later direct June-v2 approval.
- Impact: A fixture could improperly count new buyer support or attach a claimed earlier approval.
- Root invariant or contract boundary: Authenticated envelope sender and independently attested upstream source origin are distinct.
- Equivalence class and adjacent bypasses inspected: Direct buyer approval, employee report, genuine verbatim copy, summaries, and transfer across revisions or customers.
- Positive behavior that must remain valid: Preserve June-v2 as its own direct evidence and the previously authored Meridian copy control.
- Recommended invariant-level resolution: Add the earlier buyer source and actual quoted forward, bind it to that specific original if host-attested, and withhold any extra authority for summary-only or unverified sources.
- Verification needed: Trace order, byte-identical quoted body, provenance and no added origin or revision transfer.
- Evidence maturity affected: Authored source chain and fixture acceptance.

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

Align the bilingual source facts and complete the copied-approval evidence chain in one authoring revision. Clarify the first role and staff-code checkpoints and review the new freeze.

## Non-Blocking Follow-Ups

The full corpus remains to be compiled and scored. Defer live producer and production storage evidence.

## Final Outcome

Changes required on the identified Level 1 freeze.

## Review Limitations

Controlled Python sees author-selected exact source messages, distinct test origins, a fixed calibration test scope/actor and an experimental one-effect typed projection. It does not exercise scoped fixture consumers, full chronology, or live provider quality.
