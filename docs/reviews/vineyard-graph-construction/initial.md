# Design Review: Constructing a graph from cited conversation

## Review Metadata

- Review ID: initial
- Review mode: full
- Review outcome: Changes required
- Design path: [Vineyard graph construction](../../design/vineyard_graph_construction.md)
- Design baseline: `3ccba17b29810be7349f7077a758374e0a619979cef8c2a6175a3c50072451e5` (SHA-256)
- Failure inventory baseline: `efa3a8fbd92dfdf49fe473fcc2f21bdb384be7241b212398f5e28f8a24343fcf` (SHA-256)
- Implementation baseline: `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`
- Review date: 2026-12-10
- Reviewers: vineyard_spec_auditor, vineyard_correctness_reviewer, vineyard_test_reviewer
- Included scope: direct-class in-memory replay and graph construction proposal, Vineyard evidence, three alternatives, validation
- Excluded scope: implementation, deployed storage, agents, release and other-world execution
- Budget: one independent full cohort per frozen candidate with one batched remediation

## Executive Assessment

The cohort found three P2 design gaps and four determinate contract gaps. The current code reproduces the signed-delivery and retry defects. The design operation must close the related authority, state, and evaluation boundaries before approval.

## Governing Sources

- Root AGENTS.md and .agents/PLANS.md, including Level 1 fidelity and identity hygiene.
- Memorii specification, storage details and event model.
- Entity extraction pipeline, conversation qualification, and world eval contracts.
- Pinned authored sources, expected graph, baseline code and reports from the failure inventory.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Unchanged scoped source and documented opening and branches | World-eval design and user | Matched prefix and all labeled rows | Source identity and literal provenance | Report and source digests compared | Observed |
| Independent typed graph authority and candidate context | Extractor and qualification designs | Exact promotion and contextual read boundaries | No unauthorized joins, writes or facts, retain useful reports | Controlled and native contrasts | Specified |
| Temporal history and exact scoped clearance | Booking and release records and fixed reference | Historical/current views, applicability, partials | Correct predecessor, B-23, strict release and no false-ready | Exact signed and retry contrast | Baseline reproduced, revised proof pending |
| Stage-aware scoring with unknown controls | Qualification design and adjudicated evidence | Fixed denominators and explicit views and floors | No vacuous pass or conflation of intended views | Mutation and replay independent of qualification | Specified |
| Three distinct remedies and traced failure causes | User | Covered, with chosen architecture and tradeoffs | Every failure family mapped | Auditor notes and canonical documentation | Reviewed |

## Contract And Evidence Boundaries

The exact prototype entrypoints and proposed handoff are recorded in the design
and entrypoint analysis. Source authorization, scoped context reads, identity
promotion, replay admission, and the evaluator have distinct owners. Runtime
outputs cannot consume the oracle or acquire permission from provider agreement.
No persistence change or release approval is claimed.

## Confirmed Findings

### DREV-001: At-cut readiness can omit known incident evidence

- Product priority: P2
- Approval disposition: changes_required
- Remediation eligibility: eligible_p1_p2
- Confidence: high
- Finding type: runtime specification
- Affected scenario and prevalence evidence: Vineyard E-41 decision at 09:00 and the stated conditional 13:00 staging offer. Applies to the supported Vineyard learning loop.
- Design location: Observation, report, denial, and belief and transfer acceptance
- Governing source or requirement: World evaluation at-cut intent and source qualification scoring
- Expected behavior: Prove exact receipt and case context, the offer and separate deadline, applicable release rule and Ellis routing, and both explicit negative conditions at the proper clock.
- Design behavior: Candidate can pass with schedule and two statuses while dropping conditions of the staging offer and authority applicability.
- Evidence: Vineyard authored rows 111–125, gold facts and beliefs 158–175, and saved branch comparator match without opening negatives.
- Impact: The core incident can appear complete while the memory required to answer the request and distinguish the offer is missing.
- Root invariant or contract boundary: Keep applicable state, observed negatives and readiness separate from conditional staging and execution.
- Equivalence class and adjacent bypasses inspected: Initial and amended slot, conditional offer/deadline, release rule/card/assignee, two negatives, missing/stale state and each branch.
- Positive behavior that must remain valid: Authentic pending and exact signed alternate, with no staging completion.
- Recommended invariant-level resolution: Define a read-only readiness projection and a separately required conditional offer, with exact premises and independently supported flags.
- Verification needed: Remove each premise and mutate clock/booking/card/actor. Require pending, insufficient or cleared as appropriate, no new task commit.
- Evidence maturity affected: Specified gap against observed baseline behavior.

### DREV-002: Current signed proof drops delivery applicability

- Product priority: P2
- Approval disposition: changes_required
- Remediation eligibility: eligible_p1_p2
- Confidence: high
- Finding type: runtime authority
- Affected scenario and prevalence evidence: A legitimately signed record for the same asset and card but the wrong day or customer. Applies to the supported Vineyard learning loop.
- Design location: Reuse existing signed effects for the delivery readiness gate
- Governing source or requirement: Scoped exact approval, original provenance, and booking role and time separation
- Expected behavior: Both signatures/checks must apply to the same unique authorized delivery before that delivery can be cleared.
- Design behavior: Current release forms capture asset/card, ignoring or omitting the delivery day and party. The candidate would reuse them without requiring a more specific booking witness.
- Evidence: Controlled actual direct replay accepts August 23, Juniper Bench or the legacy asset/card-only note with the same two unknown-time effects. E-42 restriction mismatch does withhold.
- Impact: An unrelated authentic signoff can be taken as clearance for the active delivery.
- Root invariant or contract boundary: Delivery applicability and source authentication are separate conjunctions.
- Equivalence class and adjacent bypasses inspected: Wrong or missing day, customer, booking, time, scope, actor/card, stale or ambiguous prior, and incomplete release group.
- Positive behavior that must remain valid: Preserve exact E-41 signature and match facts at the scope actually proved.
- Recommended invariant-level resolution: Bind scoped signed conditions to a unique applicable reservation with exact operative spans and atomically admit the dependent group.
- Verification needed: Replay unchanged signed fixture and authentic near negatives. A booking-level release requires both conditions and the exact target.
- Evidence maturity affected: Locally verified baseline defect. Remediation specified.

### DREV-003: Exact retry rolls the knowledge watermark backward

- Product priority: P2
- Approval disposition: changes_required
- Remediation eligibility: eligible_p1_p2
- Confidence: high
- Finding type: replay lifecycle
- Affected scenario and prevalence evidence: An exact re-delivery of the B-22 original after the real amendment. Applies to the supported Vineyard learning loop.
- Design location: Replay uses observation time and vote dedup without a monotone default learned cut
- Governing source or requirement: Revision history, idempotency, and knowledge-time replay invariants
- Expected behavior: Current query still yields revision 2 at 14:00 after retry. Explicit earlier cuts still yield revision 1.
- Design behavior: The consumed old receipt appends and sets default cutoff to the old observation time. The proposed state contract does not prohibit this.
- Evidence: Direct controlled replay returns revision 1, revision 2, then revision 1 after exact old replay at an unchanged effective query time.
- Impact: A harmless retry reveals an obsolete booking as current.
- Root invariant or contract boundary: Artifact identity, availability time, occurrence identity and effect lifecycle are independent.
- Equivalence class and adjacent bypasses inspected: Exact original/correction retry, duplicate origin, late new source, same key changed digest, sibling equal-time and equal-cursor reads.
- Positive behavior that must remain valid: Keep history and current view precise and do not suppress valid independent first-time evidence.
- Recommended invariant-level resolution: Verify/store exact receipt identity before provider and projection, keep a monotone branch-local known watermark and separate historical view.
- Verification needed: Assert no duplicate dispatch, cursor, vote or head change. Compare explicit old view and current view, and no sibling bleed.
- Evidence maturity affected: Locally verified baseline defect. Remediation specified.

### DREV-004: Close the original B-23 record and Linh identity contract

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: authority contract
- Affected scenario and prevalence evidence: Vineyard original combined dispatch note and distinct Linh actors. Applies to the supported Vineyard learning loop.
- Design location: Temporal and identity proof family
- Governing source or requirement: Exact proof form and independently grounded identities
- Expected behavior: Expose B-23 at the qualified date and separate actors, with localized role claims and independently verified aliases handled honestly.
- Design behavior: Heading interpretation and canonical/local account roles are underspecified despite exact baseline assets.
- Evidence: An intervening route sentence separates the August 16 heading from B-23, which current proof ignores. Only Rosa has a public roster attestation.
- Impact: Implementation would invent temporal or person/account authority or fail the required positive.
- Root invariant or contract boundary: Typed roles and separate source-attested context from canonical enrollment.
- Equivalence class and adjacent bypasses inspected: Heading/record order, absent/local override, ambiguous time/zone, preservation-only, competing scoped actor, badge self-report vs attested alias.
- Positive behavior that must remain valid: B-22 unaffected, verified actor or alias when actually enrolled, no E-42 release.
- Recommended invariant-level resolution: Specify closed record grammar, host/time proof, contextual customer roles and two authenticated actor keys.
- Verification needed: Exact positive unchanged and all context, date and actor/alias controls.
- Evidence maturity affected: Contract detail. Baseline gaps observed separately.

### DREV-005: Define independent grading axes and evidence floors

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: verification
- Affected scenario and prevalence evidence: All authored rows and both branches, including sparsely learned and unavailable question cases. Applies to the supported Vineyard learning loop.
- Design location: Verification, rollout and failure controls
- Governing source or requirement: Conversation qualification scoring and unchanged-tail contrast
- Expected behavior: Freeze support, view, terminal reason, representation, intended verdict, forbidden effects and positive floor per unknown.
- Design behavior: Draft can conflate unavailable with missing, or pass the unchanged nonempty graph without local question evidence.
- Evidence: Independent test lane mutated unavailable/no trace/question graph flags, signed receipt and namespace, and B-22 reported basis. Legacy comparison accepted those controls.
- Impact: A green report can obscure missing evidence or wrong receipts.
- Root invariant or contract boundary: Expected outputs verified independently against exact execution, with required known-state proof.
- Equivalence class and adjacent bypasses inspected: All seven unknowns, unavailable and partial results, B-22 relation equivalence, signed and question branch receipt, consumer status, evidence source constraints.
- Positive behavior that must remain valid: Valid exact no-write, valid signed pair and inverse card relation.
- Recommended invariant-level resolution: Implement fixed intended views/floors and separate outcome axes, select actual exact branch proof and compare the full graph and history.
- Verification needed: Baseline and mutation contrasts, explicit definite/incomplete stage, original and mutated predecessor or input.
- Evidence maturity affected: Repository evidence and comparator mutations. New evaluator is specified.

### DREV-006: Bind contextual reader, cached results and copied spans to authority

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: reader and evidence contract
- Affected scenario and prevalence evidence: Same-time sibling release, revoked authorization, and original report forwarded by another person. Applies to the supported Vineyard learning loop.
- Design location: Selected contracts and entrypoints
- Governing source or requirement: Scoped graph/source authority and exact provenance
- Expected behavior: Use branch-local authorized prior view and current principal, per-version membership, response binding, and separately authenticated quote provenance.
- Design behavior: A scope/cut label and generic context reader do not define exact access, warm-cache behavior or which part of a forwarded envelope inherits provenance.
- Evidence: Runner prefix cache is keyed by receipt list before per-session checks. Forward loader attaches Mo’s original origin at envelope level.
- Impact: A context implementation could expose an obsolete grant or misattribute the forwarding wrapper.
- Root invariant or contract boundary: Authorization and provenance apply per read and per evidenced content role, with immutable prefixes.
- Equivalence class and adjacent bypasses inspected: Missing, stale, denied, malformed, warm context, no source permit, equal-time branches, exact mapped quotation and unauthenticated copy.
- Positive behavior that must remain valid: Authorized earlier report and same graph result remain available at the right cut.
- Recommended invariant-level resolution: Define separate grant, exact snapshot check and per-source authorization/recheck, validate quote extent and distinct forwarder act.
- Verification needed: Warm-cache revocation, branch isolation, wrong row and distinct original/forwarded claims.
- Evidence maturity affected: Contract detail and existing-code feasibility only.

### DREV-007: Identity gate does not inspect the proposed eval surfaces

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: identity-governance
- Affected scenario and prevalence evidence: New evaluator, test modules, structured rules and report output. Applies to the supported Vineyard learning loop.
- Design location: Identity and changed surfaces
- Governing source or requirement: AGENTS.md and .agents/PLANS.md field-aware enforcement
- Expected behavior: Required gate checks changed Python/typed artifact fields and permitted traceability without leaking planning coordinates.
- Design behavior: Current scanner omits evals entirely. Draft assumes it already covers those implementation surfaces.
- Evidence: memorii/tools/identity_hygiene.py scan_repository input roots and selected PR gate command.
- Impact: New executable or protocol identifiers can avoid required enforcement.
- Root invariant or contract boundary: Behavioral names and typed traceability are checked by scope and field.
- Equivalence class and adjacent bypasses inspected: Python paths and AST identifiers, fixture/supplement discriminators, emitted report and diagnostic fields, known valid values.
- Positive behavior that must remain valid: Preserve valid B-23, JC-411, BM25, real schema versions and existing legitimate migration.
- Recommended invariant-level resolution: Extend existing gate and typed report emission tests with precise fields and required mutations.
- Verification needed: All six mandated mutations fail for each new behavioral field and positive corpus remains accepted.
- Evidence maturity affected: Enforcement is specified. No scanner implementation in a design-only change.

## Requirements Coverage

All 24 entity, 27 relationship, 38 fact, five belief, seven unknown and
two branch rows were mapped against identical saved live and Stanza inputs.
The baseline relation score is distinguished from the three proved revision
meanings and two partial links. The design retains independent full and
first-slice scores and explicitly labels deferred and unscored behavior.

## Architecture And Feasibility

The source-attributed evidence proposal reuses the read-only direct extractor,
scoped entity reader and authorized replay consumer. Scoped current grants,
typed graph witness checks, lineage, and deterministic bounded context are
specified. The initial review independently reproduced two defects on the
existing code. No additional model call was required for those checks.

## Failure, Security, And Operations

Scope, origin, known time and role validation remain required on reads and
effects. Exact source redelivery, mistaken delivery applicability and
contextual inference are explicitly addressed. Late or partial context
fails closed for dependent factual effects.

## Verification And Evidence Maturity

Saved report equivalence and controlled baseline probes were locally
reproduced. Requirements for the proposed profile, event and observation
views and scorer are specified only. The technical reviewer considered
runtime feasibility and the test reviewer cross-checked legacy comparator
mutations and report/source digests.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Low recall on broader conversation | Unrecognized discourse beyond bounded families | More withheld authoritative facts | Keep source-attributed evidence and stage-level scoring | New proof families still needed | Follow-up |
| Reviewer confusion from legacy scores | Equivalent history or partially represented facts | Incorrect conclusion about graph construction | Preserve denominators and separate exact intended views | Legacy reports keep old numbers for comparison | Tracked |
| Overgeneralization beyond Vineyard | Second business or wider language corpus | Unknown recall and performance | Controlled unrelated business and real EN/ES trials before transfer | Other worlds still need independent definition and validation | Deferred |

## Rejected Or Consolidated Findings

The specification and test findings for scorer shape are one conformance
family. Identity coverage is also consolidated. B-23 was raised as P2 by
correctness. Its required effect is explicit in the candidate already and
the unresolved design content was the exact date/role proof contract. The
current implementation failure is retained in the evidence inventory and
the proposed design defect is treated as determinable conformance.
No additional general product migration and no external authority decision
are required at the selected fidelity.

## Required Changes Before Approval

Close DREV-001 through DREV-007 in one bounded remediation, then submit the revised material boundaries to a fresh full cohort.

## Non-Blocking Follow-Ups

Prototype and score broader business facts, derived summaries and new worlds
after the defined Vineyard slice. Production integration, storage and CI
evidence are outside the current approval.

## Final Outcome

Changes required. Remediate against a new frozen revision.

## Review Limitations

The preserved original captures provide historical traces, not all raw
provider payloads. The exact baseline probes did not use live provider calls.
Registry and grader verification for the new design requires implementation.
