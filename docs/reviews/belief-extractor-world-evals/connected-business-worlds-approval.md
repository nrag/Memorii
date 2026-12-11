# Design Review: Connected business worlds for belief extractor evals

## Review Metadata

- Review ID: connected-business-worlds-approval
- Review mode: full, Level 1
- Review outcome: Approved
- Design path: docs/design/belief_extractor_world_evals.md
- Design baseline: 624979ffc0003629863e7d4e6012b5f81cdd750c9e398c2c213b27cda3c029df
- Authored world baseline: c37cf08a1c67f1b8bab14cc7e898c5f3ea7627855464dafc9018d250a8b8f8aa
- Design WorkPlan baseline: f6281e5089b26e866a0bd9a387b4b74db4861faa074e68b4ffa3cfe0b322a52f
- Feasibility evidence baseline: 95393de7340ae922ad2c5e39e85fdde07ed486c1027eec940944273b832d94fc
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with the controlled-probe source digests
- Review date: 2026-12-06 Pacific
- Reviewers: business_world_spec_auditor, business_world_correctness_reviewer, business_world_test_reviewer
- Included scope: persistent business settings, bilingual messages and labels, shared history, connected episodes, and compatible replay and verification plan
- Excluded scope: fixture implementation, production graph storage, Hermes, provider quality, CI, and release

## Executive Assessment

The three independent reviewers approved the revised authoring bundle and Level 1 design. The four initial findings are closed on this freeze. The authored corpus has 15 employee profiles, 38 bilingual mainline delivery pairs and one bilingual separately authorized companion pair, plus declared branches. Each business has two connected episodes and a qualifying later effect that depends on prior evidence.

## Governing Sources

[World eval design](../../design/belief_extractor_world_evals.md),
[authored worlds](../../design/belief_extractor_worlds.md),
[design WorkPlan](../../work/belief-business-worlds/design.plan.md),
[read-only extractor](../../design/entity_extraction_pipeline.md),
[temporal retrieval](../../design/semantic_temporal_retrieval.md),
[core specification](../../design/memorii_spec.md),
[event model](../../design/event_model.md), and
[simulator](../../design/latent_graph_simulator.md).
The prior [history-discriminator review](history-and-revision-approval.md)
governs the preserved design behavior.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| BBW-01 Three enduring five-person firms | User | Authored business drivers, roles, practices, history and emerging information | Each firm has two connected episodes, recurring entities and explicit hidden and visible facts | Bilingual narrative and label audit | Satisfied at design fidelity |
| BBW-02 Actual history and later deltas | User and inherited evaluator | Cold replay, warm incremental and fixture branches | Each matched contrast preserves common prerequisites. Later action consumes actual inherited evidence. | Controlled exact messages and prescribed future full replay | Satisfied at design fidelity |
| BBW-03 Authority, dispute and provenance | Extractor, event and temporal contracts | Typed messages, candidate versus admitted, exact sources | Prior restoration remains historically visible. No scope leak or hidden/unsupported state mutation. | Contract review and future fixture/scorer mutations | Satisfied at design fidelity |
| BBW-04 Split and bilingual evidence | User and simulator | World family is split unit; two authored languages | Neither alternates, translations nor companion replay crosses splits. Stage evidence is visible. | Family, format and exact controlled source audit | Satisfied at design fidelity |

## Contract And Evidence Boundaries

The private world and its character knowledge belong to the author and
evaluator. Runtime inputs are typed delivered evidence and scoped reads.
The current read-only extractor proposes changes. Fixture admission,
future sequence replay, gold IDs and independent scoring have separate
owners. Reference snapshots provide diagnostics only.

## Confirmed Findings

The [immutable initial review](connected-business-worlds-readiness.md)
records the original observations. Their verified resolutions are:

| Initial finding | Verified resolution |
| --- | --- |
| DREV-001 | All four Spanish work messages use supported, natural phrases with the same grounded assets and distinct job identifiers. The exact four work rows yield qualified action-state additions in each language, with complete empty graph reads and concrete occurrence keys. |
| DREV-002 | Meridian's common T-12 roster and separate T-14 denial establish the independent person and task anchors. Alternate runs reach a complete proposition comparison and withhold for correction target or authority verification rather than unresolved endpoints. The positive case can propose the grounded unseeded replacement. |
| DREV-003 | Meridian's later warranty lead check must target the actually admitted successor and retain earlier evidence and the dispute outcome. A third, late same-slot historical report carries its older effective date and cannot replace the newer current lead. Controlled historical probes still return unverified/review in both languages, consistent with the recorded containment. |
| DREV-004 | Meridian, Larkspur and Harborlight each have an exact later qualifying message whose modeled earlier version wins an attachment. The respective ablated result is review, add and add. The design requires exact actual provenance and rejects no-later-read and wrong-target mutations. |

There are no unresolved changes-required findings at Level 1.

## Requirements Coverage

The corpus defines three business problems and five employees each, a
timeline with related episodes, and stage-specific labels. Real fixture
implementation must preserve exact family membership and score the
admitted mainline, diagnostics and unsupported outcomes separately.

## Architecture And Feasibility

The existing class is composed with a controlled SDK and typed test graph.
The bilingual probes exercise production class behavior for the declared
source forms. Injected graph states prove the matched branch outcomes
given those states. Complete cold reconstruction, warm branch binding,
authority isolation and fixture writes remain implementation work.

## Failure, Security, And Operations

The review considers unsupported claims, wrong scope, altered origins,
confounding prerequisites, late facts, copied evidence and invalid label
membership. No new production entrypoint, migration, compatibility
boundary or provider authorization change is introduced.

## Verification And Evidence Maturity

The probe files, source digests, and authored text are frozen. Both EN
and ES cases demonstrate the role, schedule and identity branch behavior
under controlled comparisons. All 124 existing direct-class regressions
passed. This work establishes authoring and feasibility evidence for the
design. It supplies no operational or live quality evidence.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Typed prior was never learned | Same-message branch uses injected or missing state | False apparent history dependence | Check actual prefix, vary only declared evidence, keep separately injected diagnostics | World runner still required | Specified |
| Fictional profiles leak to runtime | Bundle, report or allowlist materialization | Benchmark grants unsupported knowledge or authority | Explicit separated projections, independent scope and mutation tests | Implementation not yet tested | Specified |
| Broader business claims need qualification | Preference, artwork, access or permit change | Intended effect can remain unfulfilled | Score candidate, policy safety and intended effect separately | Rule coverage and live quality deferred | Disclosed |

## Rejected Or Consolidated Findings

Adjacent examples with the same invariant are consolidated below or in
the closed initial report. Missing real scorer or provider evidence
remains distinct from an observed product bug.

## Required Changes Before Approval

None on the frozen Level 1 authoring and design revision.

## Non-Blocking Follow-Ups

Compile the three development worlds into typed fixtures with reviewed exact offsets, public authority and final gold labels. Prove actual replay, consumer admission, dispute reads, scorer sensitivity, scope isolation, and isolated native and live producer measurements in separate implementation work. Any future broader business or historical effect needs independently qualified support.

## Final Outcome

Approved for the named Level 1 freeze.

## Review Limitations

Controlled bilingual witnesses give local feasibility for exact messages and modeled typed predecessor states. The review establishes neither compiled cold/warm reconstruction nor durable effects or live performance. The revised design approves the connected business corpus and contract for implementation only.
