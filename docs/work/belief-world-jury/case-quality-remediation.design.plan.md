# Make numeric jury reference grades defensible

- Work ID: belief-world-jury-case-quality-remediation
- Work type: design
- Delivery fidelity: 1, development jury evidence
- Status: proposed
- Coordinator: Codex
- Created: 2026-12-09
- Last updated: 2026-12-09
- Parent WorkPlan: [Case quality review](design-review.plan.md)
- Related WorkPlans: [Numeric grading](numeric-scoring.implementation.plan.md)
- Canonical inputs: [Case quality findings](../../reviews/belief-world-jury/2026-12-09-numeric-case-quality.md)
- Expected outputs: a reviewed adjudication contract and a fresh case-review baseline

## Objective

Resolve the confirmed reference conflicts before using agreement as a
decision gate. Define the matched subset for EN/ES comparisons.

## Completion Contract

Specify independent grade adjudication, rules for materiality and
critical flags across dimensions, and how to retain agreed alternate
interpretations. Specify paired locale verification and a fresh
review of the affected fixture and reference matrix before approval.

## Scope

Required review dispositions DREV-001 and DREV-003. The diversity,
abstention, and grade-justification follow-ups remain separate evidence
work. This is a proposed handoff from the completed review.

## Constraints And Invariants

Preserve train and held-out family separation, the 4.5 threshold,
and strict literal citation binding. Confine held-out adjudication
to an independent review lane. Keep its case details and language
changes outside prompt tuning.

## Identity And Coordinate Hygiene

Finding IDs serve review traceability only. Fixture names and case
identifiers follow the existing jury conventions.

## Change Impact And Verification Closure

Verify score and rationale changes against visible source facts and
the frozen numeric anchors, then recheck every reference digest and
case key. Confirm that the working agreement threshold and request
bytes remain stable if only labels change.

## Production Entrypoint Bindings

No product changes in this handoff. The review concerns local jury
fixture selection and post-judging reference comparison.

## Sources Of Truth

The case quality review, the world jury design, and the frozen
rubric and reference identities named in the report.

## Current State

The case review identified label conflicts and bilingual comparison
confounds. Fixture and code edits are pending separate remediation.

## Assumptions And Open Questions

Adjacent grades can be defensible when the existing anchor leaves
materiality unclear. The design should define when to clarify the
rubric, regrade a reference, or keep a case diagnostic.

## Milestones Or Experiments

Agree on adjudication and matched language controls. Freeze the
remediated inputs and seek a bounded review against that baseline.

## Progress Log

- Recorded the review handoff.

## Evidence Log

- The case quality review identifies confirmed examples and counts.

## Decision Log

- Keep the review read-only and record remediation separately.

## Review Log

- The full corpus review completed. Remediation review is pending.

## Blockers And Limits

The held-out receipt is restricted to the review workflow. This
handoff does not start adjudication or authorize a live run.

## Next Action

Use the design workflow to define the independent adjudication and
matched-pair comparison rules against the confirmed findings.

## Outcome And Retrospective

Pending separate remediation design.
