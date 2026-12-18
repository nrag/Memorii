# Review of grounded message reading

- Work ID: grounded-message-reading-review
- Work type: investigation
- Delivery fidelity: Level 2 trial design, synthetic evidence scoped to Level 1
- Status: complete
- Coordinator: main thread, read-only on reviewed design
- Created: 2026-12-17
- Last updated: 2026-12-17
- Parent WorkPlan: design.plan.md
- Related WorkPlans: ../retrieval-first-memory/selection-review.plan.md
- Canonical inputs: docs/design/retrieval_first_memory.md and [verification.md](verification.md)
- Expected outputs: immutable reports in docs/reviews/retrieval-first-memory/grounded-reading-*.md

## Objective, scope, completion contract

Full review of the integrated retrieval and reader design with all five lanes.
Read [design.plan.md](design.plan.md) for authorities, entrypoint bindings,
scope exclusions, identity, changed surfaces and gates. Preserve deterministic
native limits and original-source eligibility. No runtime, model, storage,
agent, label or implementation changes. Review requires reconstructed
requirements, independently validated priority and disposition, reconciled
evidence, source-to-gate and naming checks, three independent roles, validated
reports and fresh final approval. No unresolved validated P1/P2 or blocking
finding may remain for approval. Return defects to the design owner.

## Review baseline and evidence

- Design SHA-256 e1e84a5e5e12cdf3e74853814bcc3beeec2374852560f62e39fc6a8c079d32bb.
- Implementation c0d837c4f81973146e6bf2fc5422f73e6856c8c7 plus protected inputs
  754dfb94e353e26b3affe0a790eb4f7c5a827aa9e333617ee791705e86260aa2.
- Core authority digest 194f2efcce97d2722a65beeca0b169a11849cfab09e2fbf634c577fa3e766fb4
  using the sorted-file method from the design plan over AGENTS.md,
  .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md and under docs/design
  memorii_spec, memorii_storage_details, event_model, semantic_temporal_retrieval,
  prompt_contracts and latent_graph_simulator (each Markdown).
- Earlier reviews under docs/reviews/retrieval-first-memory cover previous
  snapshots. Evidence, matrix, owner choices and limits are in verification.md.
  The current review owns only its records. No code or contract edits here.

## Milestone, decision, progress and delegation log

One approval decision. First full cohort, bounded delta only for affected
roles, full review after material change and fresh final cohort. Three
correction batches maximum, otherwise stop with the remaining blocker.
Use artifact-only roles spec_auditor, correctness_reviewer and test_reviewer,
inherited model, read-only independent judgments. The coordinator validates
all findings before handing off any correction. No paid inference.
The review script lives at .agents/skills/review-design/scripts/validate_review_report.py.

## Current state, risks and limits

2026-12-17. Design candidate frozen. No external authority for native model
access, no transfer evidence, no release readiness claim. A new full review
is required on material semantic changes. No ordinary trial policy depends
on any of the three unresolved production choices.

## First full review and handoff

2026-12-17. Candidate e1e84a5e5e12cdf3e74853814bcc3beeec2374852560f62e39fc6a8c079d32bb at dirty tree
e964849735094f443789c8439a80aa267e980a2044a0e748912afc7de5d01854. Independent inherited-model read-only roles
grounded_spec_auditor, grounded_correctness_reviewer and grounded_test_reviewer
completed full specification, operational and evidence passes respectively.
[Initial report](../../reviews/retrieval-first-memory/grounded-reading-initial.md).
All confirmed one determinate transition omission (DREV-101, duplicate
DREV-201 and DREV-301). DREV-302 is an evidence wording caution only.
No validated P1/P2. Handoff to build-design for the bounded contract
correction. No scope expansion. A new full review will inspect this
material boundary and final approval.

## New full approval baseline

73752fce2ce7b9b4b2c8a72c4fb54fa69acc65da32ea98febdd94e54dcdc6852 with verification record
c15819d68d8f572da8b8669ed65d468fb2a778f5cb13540a4925a2a5ee5405af.
Same protected work and evidence claims. Prior review closed with one
architecture clarification. Independently check the whole candidate,
including fact advancement and qualifying links. Cost ledger uses
artifact-only, inherited-model fresh reader_spec_final,
reader_correctness_final and reader_test_final. The corrected family is
the new information. No unrelated product-remediation round.

## Final review log and disposition

2026-12-17. Fresh independent full approval by reader_spec_final
(requirements and authority), reader_correctness_final (operations and
state transitions) and reader_test_final (behavioral evidence and transfer).
All used inherited models with no context fork or writes. The coordinator
rechecked each material result against artifacts. DREV-101 and duplicates
DREV-201 and DREV-301 are resolved. DREV-302 is addressed as an evidence
qualification. No new validated issue. The [final report](../../reviews/retrieval-first-memory/grounded-reading-final.md)
records the 150 transition combinations, seals, limits and independent
decisions. One contract correction and no product-remediation rounds were
needed. Two full cohorts including final approval, no extra paid experiment.

## Evidence log and outcome

The final dirty freeze is a1a9b7e40f0c9142e4ba5bbfcc3ac059ea9ca3c0aaaef5ce86c37db5fd8476a7.
Both reports passed the repository validator. The revision-bound
closure, changed surfaces and focused gates for this exact review are
recorded in the [shared evidence ledger](design.plan.md#final-evidence-record).
No trigger, authority or persistence change required an updated mapper.
Review completed as Approved. No outstanding decision blocks implementation
planning. Cross-world evidence and production behavior remain outside this
judgment.

## Next action

None. The review operation is complete.
