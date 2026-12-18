# Evidence selection design review

- Work ID: evidence-selection-review
- Work type: investigation
- Delivery fidelity: Level 2 design and Level 1 synthetic evidence
- Status: complete
- Coordinator: main thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: evidence-selection.plan.md
- Related WorkPlans: design-review.plan.md, indexes.plan.md
- Canonical inputs: retrieval_first_memory.md, memorii_spec.md, linked plans and evidence
- Expected outputs: immutable reports under docs/reviews/retrieval-first-memory

## Objective and completion contract

Full independent review of the opt-in retrieval design with special attention
to the amendment. Close only after all three roles, direct reconciliation,
fresh final cohort, structural validation, explicit remaining gaps and outcome.
Budget one initial pass, up to two bounded remediation cycles and a fresh
final pass. Stop for an external decision if required.

## Scope, sources of truth and invariants

AGENTS, .agents/PLANS.md, review-design and the parent evidence-selection plan
identify the authority order, mapping, requirements, evidence and attack
matrix. Inspect the full design for compatibility and regression. No changes
by reviewers, runtime implementation, provider calls, certification or
sign-off on production adoption. No restriction to a particular model is implied.

## Current state, identity and evidence log

Baseline c0d837c4f81973146e6bf2fc5422f73e6856c8c7, 258 pre-existing local
file digests inventoried with manifest SHA-256
8c0426ad05675fd7fac8ffa435035dcf1bbfa957d1087e963df080bdb61e7d8d.
Pre-edit hashes in specification and detailed design order
d137800547afa4ef8e500ed0473949112c29c05e26e76eecf5228fbf0810f5ad and
9383aa9944af5573027834a0d2dca3d1157d9953d1021f3ae4987f304822d50e.
Candidate one SHA-256 in the same order
3f453cc758b6dcf66910c0804d80237840200e345dc1c2923427741f3d71dbdf and
b3c67873c400e689126f9a681ad4374cc4ab88d0078b2df65b351b1b7ada6634.
Preflight, omissions and scoped evidence in the parent. No generated authority.

## Assumptions and open questions

Preserve the three open policy decisions. No inference about answers from
retrieval counts, no approval of implementation or rollout.

## Milestones and progress log

2026-12-16. Freeze documents, replay saved grades, reconcile findings, check
any correction against affected siblings, then run a fresh final review.

## Decision and review log

Delegated independent read-only passes to search_spec, search_correct and
search_test on the inherited model for requirements, correctness and evidence.
No reviewer owns edits. The reviewer for evidence also reconstructed the
rankings and packets independently. The coordinator confirmed DREV-201,
consolidated DREV-101 and DREV-301 and validated the
[initial report](../../reviews/retrieval-first-memory/evidence-selection-initial.md).
The design writer closed the query-classification ambiguity with a single
rule across all search routes. The control reproduction is in the parent.

Full final review, 2026-12-16. Same specification, detailed design SHA-256
4c7ff9d84eb6c0754b87f7f3b1eed54e2e1418ced09c219214ca77dbd419cd77.
Fresh, independent, read-only reviews used artifact-only context and the
inherited model. fresh_spec and fresh_correct approved. fresh_test approved
with one P3 follow-up. The coordinator verified the historical packet sizes
and matched reader hashes. The revised control identity and dependent-query
rules resolve DREV-101, DREV-301 and DREV-201. DREV-601 is recorded only.

## Closure checks

Review input manifest SHA-256
05e75a7ecf464e36592bb892d361c9e22f6b7b029a0b21b40594872fcd8538fe
on the first candidate and
533a4eee71b0c19bcdc8a519af87f633a07783667bdbb25856e6f62114053b37
on the second. Fingerprinted modified and untracked nonignored paths in
git ls-files -m -o --exclude-standard -z order with shasum -a 256 per path.
The two edited input documents retained their pre-existing amendments and
256 other paths kept their original hashes. The specification and detailed
design have the same digests as at final review. The review and design
logs were then closed.

Local focused checks with the shared Python environment and checkout
memorii plus evals/source_extraction on PYTHONPATH used python -BP -m pytest
-W error -p no:cacheprovider -q. Passed 32 checks across iterative_search/test_pilot.py,
message_search/test_search.py, projection_search and pg_search. Passed eight
more in memorii/tests/unit/core/test_retrieval_planner.py and
test_native_receipt_indexes.py. These exercise existing code only. Checked
the report structures with .agents/skills/review-design/scripts/validate_review_report.py,
relative links, identity use, open decision count, hashes and diff whitespace.

## Blockers and limits

Local saved outputs are exploratory. Reproduction outside this checkout
requires those inputs. No live-call evidence created by this review.

## Next action

None. Review closed.

## Outcome and retrospective

[Approved with follow-ups](../../reviews/retrieval-first-memory/evidence-selection-final.md)
at the recorded design level. One historical heading clarification remains.
No unresolved P1/P2, conformance action or external approval blocker.
