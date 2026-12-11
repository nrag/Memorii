# Design Review: Connected business worlds for belief extractor evals

## Review Metadata

- Review ID: connected-business-worlds-readiness
- Review mode: full, Level 1
- Review outcome: Changes required
- Design path: docs/design/belief_extractor_world_evals.md
- Design baseline: 9f1c745df59cefc8b3f665bf94ac7ed7cecd014718da8d9f168666e031fd9bab
- Authored world baseline: 68003a75343df8661beb939900d4912cfd83b172f73851cc67575da2c31ccd04
- Design WorkPlan baseline: f83c0cfdeb15bd0b2e12eb4cd3b29c4710cbbd1f35b4de6647be234d2464e751
- Feasibility evidence baseline: 137f748014c4ab7c361a43c372560ff48b9ae1a75176a567d8e97dd1cbc51655
- Implementation baseline: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de with the controlled-probe source digests
- Review date: 2026-12-06 Pacific
- Reviewers: business_world_spec_auditor, business_world_correctness_reviewer, business_world_test_reviewer
- Included scope: persistent business settings, bilingual messages and labels, shared history, connected episodes, and compatible replay and verification plan
- Excluded scope: fixture implementation, production graph storage, Hermes, provider quality, CI, and release

## Executive Assessment

The three firms meet the user's world definition. Four grouped Level 1 authoring and verification findings require bounded conformance work. Exact authored source probes confirmed the grammar and missing-anchor consequences. No product P1 or P2 finding was established.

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
| BBW-01 Three enduring five-person firms | User | Authored business drivers, roles, practices, history and emerging information | Each firm has two connected episodes, recurring entities and explicit hidden and visible facts | Bilingual narrative and label audit | Specified |
| BBW-02 Actual history and later deltas | User and inherited evaluator | Cold replay, warm incremental and fixture branches | Each matched contrast preserves common prerequisites. Later action consumes actual inherited evidence. | Controlled exact messages and prescribed future full replay | Changes required |
| BBW-03 Authority, dispute and provenance | Extractor, event and temporal contracts | Typed messages, candidate versus admitted, exact sources | Prior restoration remains historically visible. No scope leak or hidden/unsupported state mutation. | Contract review and future fixture/scorer mutations | Changes required |
| BBW-04 Split and bilingual evidence | User and simulator | World family is split unit; two authored languages | Neither alternates, translations nor companion replay crosses splits. Stage evidence is visible. | Family, format and exact controlled source audit | Specified |

## Contract And Evidence Boundaries

The private world and its character knowledge belong to the author and
evaluator. Runtime inputs are typed delivered evidence and scoped reads.
The current read-only extractor proposes changes. Fixture admission,
future sequence replay, gold IDs and independent scoring have separate
owners. Reference snapshots provide diagnostics only.

## Confirmed Findings

### DREV-001: Spanish authored actions do not reach the claimed qualified path

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: fixture conformance, tier 1 usability and correctness
- Affected scenario and prevalence evidence: The two planned and two completed work deliveries in Meridian and Larkspur, including the required L-8 ablation anchor.
- Design location: Authored World draft Meridian and Larkspur message tables; direct language rules in belief_extractor_eval_fixture.py.
- Governing source or requirement: BBW-02 and BBW-03; the exact bilingual authored rows must produce the indicated supported controls.
- Expected behavior: Exact authored action clauses qualify and ground their distinct occurrences under the trial rules.
- Design behavior: Spanish uses el cambio de cable or sobre la prensa where the current pattern declares la and sobre el.
- Evidence: Three reviewers or the coordinator made direct controlled calls. The four Spanish action cases were unverified or could not ground the required anchor. English counterparts qualified. The older contrast probe supplies L-8 by hand.
- Impact: The primary Spanish schedule ablation and earlier completion/maintenance controls could fail without diagnosing extraction of the intended contrast.
- Root invariant or contract boundary: A control declared Qualified must fit the actual source and qualification contract; a preinjected fixture cannot replace the prior.
- Equivalence class and adjacent bypasses inspected: Planned and completed work, both affected companies, both article positions, separate action and schedule grammar, both languages.
- Positive behavior that must remain valid: Exact schedule dates, separate work occurrences, and isolated broader candidates.
- Recommended invariant-level resolution: Author natural qualified Spanish clauses using the same behavioral asset IDs, and prove exact English and Spanish source clauses for all four work rows.
- Verification needed: Check action qualification, typed key grounding, and proposal disposition under controlled source transport.
- Evidence maturity affected: Design conformance and controlled feasibility.

### DREV-002: Meridian alternate prefixes drop required identity evidence

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: history contrast conformance, tier 1 usability and correctness
- Affected scenario and prevalence evidence: Wrong-predecessor and absent-predecessor episodes in both languages.
- Design location: The original Meridian authored history and matched contrast.
- Governing source or requirement: BBW-02 and BWD-01 preserve non-target inputs and the two paths through actual cold history.
- Expected behavior: Correction comparison sees both the same anchored T-14 and the same grounded E-17 prior person throughout.
- Design behavior: Removing the Nerea lead group also removes the only qualified exact E-17 evidence and may remove the T-14 anchor.
- Evidence: Controlled calls with only the visible predecessors returned relationship_endpoint_unresolved. The main witness provides both identities independent of that text.
- Impact: Both review outcomes can reflect missing endpoints instead of different or missing eligible role history.
- Root invariant or contract boundary: A matched history intervention changes only the declared target state plus explicit descendants.
- Equivalence class and adjacent bypasses inspected: Original group, alternative other leader, group ablation, reference fallback, neutral independent messages, and possible result-local replacement.
- Positive behavior that must remain valid: Do not seed identities from private profiles. Keep a missing actual predecessor visible.
- Recommended invariant-level resolution: Deliver independent qualifying Nerea identity and T-14 anchoring evidence before the three branches. Preflight source-grounded endpoint and role coverage.
- Verification needed: Primary compiled tests must verify both links and distinguish correction target rejection from missing identity coverage.
- Evidence maturity affected: Design conformance and controlled feasibility.

### DREV-003: The new roster omits inherited correction follow-up and same-slot late report checks

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: requirements completeness, tier 1 usability and correctness
- Affected scenario and prevalence evidence: Meridian current role correction and historical transition controls.
- Design location: Original Meridian correction and temporal branches; previous world evaluation WorkPlan BWE-02 and BWD-02.
- Governing source or requirement: Previously reviewed obligations for unseeded replacement, qualified successor follow-up, and late same-slot history handling.
- Expected behavior: An accepted correction can adopt the grounded new person, a later qualified source can target the real successor, and a late old role report cannot override a newer role.
- Design behavior: The authored roster checks only preserved lineage after correction and includes only two temporal branches. The Larkspur late completion changes a different occurrence.
- Evidence: A cold or warm runner could fail to attach follower evidence or incorrectly apply a late same-slot claim and still match the frozen roster.
- Impact: Wrong graph publication or history handling remains undiscriminated.
- Root invariant or contract boundary: Expected successor lineage and ordered observed/effective history must be tested at their actual update boundaries.
- Equivalence class and adjacent bypasses inspected: Unseeded versus known replacement, later factual evidence and unrelated noise, delayed same-slot claim and unrelated late work.
- Positive behavior that must remain valid: Keep the previously retired record and unsupported safe-review handling.
- Recommended invariant-level resolution: Add a qualified successor attachment, protect against orphan adoption, and add a third later-delivered same-slot historical report branch.
- Verification needed: Require exact admitted successor target, preserved original citations, no dispute reopening, and safe historical isolation across both clocks.
- Evidence maturity affected: Design conformance and controlled feasibility.

### DREV-004: Later episodes can pass without consuming carried evidence

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: verification completeness, tier 1 usability and correctness
- Affected scenario and prevalence evidence: The second episode in each business.
- Design location: Original episode tables and BBW-02 connected mainline checks.
- Governing source or requirement: The user requires evolving companies and a measurable effect of shared earlier evidence in a later episode.
- Expected behavior: At least one supported positive later step has a different witnessed effect when earlier eligible evidence is withheld.
- Design behavior: All meaningful matched actions are in first episodes; later checks accept a fixed earlier graph plus unqualified candidates or no-ops.
- Evidence: A mutation that disables learned reads after the episode boundary preserves every cited earlier edge and can satisfy later-stage no-op labels.
- Impact: Two connected stories would be executed as independent observations for reasoning purposes without a failing result.
- Root invariant or contract boundary: Cross-episode dependencies must be exercised by an actual decision and not inferred from preserved bytes.
- Equivalence class and adjacent bypasses inspected: Later role follow-up, schedule support, same-scope role continuation, and candidate-only or forbidden mutations in all companies.
- Positive behavior that must remain valid: Retain negative and unsupported scenario coverage, and a separate check for preservation.
- Recommended invariant-level resolution: Author a qualified fixed-message later step for each business with a mainline attachment and a materially distinct withheld-history result.
- Verification needed: Compare exact learned prefix and next effect, then prove no-later-read and stale-target mutants fail.
- Evidence maturity affected: Design conformance and controlled feasibility.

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

Resolve all four conformance findings in one authoring and evidence cycle, then freeze the revised documents and have all three reviewers reconsider them independently.

## Non-Blocking Follow-Ups

Future work includes typed fixtures, real runner proof, corpus split enforcement and separately attributable native or live producer quality.

## Final Outcome

Changes required for the named Level 1 freeze.

## Review Limitations

Examination used the local read-only class, controlled provider and designed outputs. The annotated corpus is not itself an executable fixture.
