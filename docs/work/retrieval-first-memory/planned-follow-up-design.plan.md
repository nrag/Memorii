# One grounded search after ranking

- Work ID: planned-follow-up-design
- Work type: design
- Delivery fidelity: 2, authorized direct class
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: indexed-context-design.plan.md
- Related WorkPlans: indexed-context-implementation.plan.md
- Canonical inputs: specification 10.6, storage 1.4, prompt contracts and retrieval_first_memory.md
- Expected outputs: standard follow-up section in retrieval_first_memory.md

## Scope and decision
Clean 1c184fcf. User wants Luna planning on by construction. Existing
identifier-only search misses semantic gaps when lexical coverage appears
complete. Vineyard complete at twelve went from 28 to 30 with one round,
no improvement with two. Keep scope and chronology, no Hermes, native
processing change, grading change, paid experiment or extra round.
Use existing typed search and registered journal, no new persistence.
Revert direct composition and discard derived receipts to roll back.

## Acceptance and review matrix
R1 Full and sparse pools, no lexical gap, Terra and Luna, exact policy
and replay. R2 Grounded terms, bad IDs, duplicate or reordered query,
injection and future exclusion. R3 All channels, protected merge, failure,
no new evidence, bounded calls and unchanged controls. Python 3.12
controlled transport only. Behavioral planner names and versioned YAML,
no experiment IDs in code, fields, files or commands. No CI pin changes.
No writer active. Spec, correctness and test reviewers inspect this section.

## Next action
None. SHA256 593c966b0fd851cf7d6b3e1af12bbdb5d02081f934f227e4d8f2ef50f3422926.
Spec, correctness and test reviewers cleared the scoped design. Rebuilt
R1-R3 require a full-pool test, protection of witnesses, receipt binding
and unchanged historical controls. No validated product gaps. Design only.
