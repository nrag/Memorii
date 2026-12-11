# Implement cited Vineyard graph construction

- Work ID: vineyard-graph-construction-implementation
- Work type: implementation
- Delivery fidelity: 1, direct-class graph replay
- Status: complete for implementation and native replay
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Reviewed design](design.plan.md)
- Related WorkPlans: [Baseline failure inventory](failure-analysis.md), [conversation qualifier](../belief-world-evals/conversation-qualification.implementation.plan.md)
- Canonical inputs: recovery checkout `695b4920c1163f03d6c4b029727e7c6a4e6f83e7` and [design](../../design/vineyard_graph_construction.md) SHA-256 `132d6131209ebf8d48d42d414e066841a755e84007b2635c33e9d54a1a012c99`
- Expected outputs: integrated direct extractor, scoped replay, independent incident report, native Stanza proof, and exact live command

## Objective and completion

Instantiate `BeliefAwareEntityExtractor` in the normal direct evaluator and
replay the original Vineyard messages and both independent branches. Verify
B-23 and its original citation, distinct attributed people, separate
observations and forward origin, exact delivery-scoped release, no-write
with enough evidence, retry stability and authorized fresh-view recovery.
Review the frozen candidate and record the exact native outcome and live
command. The user will run live Luna privately. Harborlight, durable-store
integration, Hermes, release workflow and provider calls by the coordinator
are outside this slice.

## Scope, ownership and change impact

Work in an isolated copy of the clean recovery branch. The main worktree and
memory-accumulation design edits are user-owned. Preserve source corpus,
reference, attested fixture content and historical saved reports. New
grading expectations are opt-in eval-only inputs. New types are in-memory
and additive. Source proof code cannot read expected fixture outputs. The
native CLI instantiates the direct class, and replay invokes its normal
source, resolve and assess stages to capture the same result and hand it to
the authorized consumer.

## Bindings, validation and known failures

| Required behavior | Actual entry and authority | Required proof |
| --- | --- | --- |
| Evidence and scoped booking facts | make_session -> BeliefAwareEntityExtractor.extract_source / resolve / assess, then local proof and exact source policy | Direct-class unrelated IDs, source types, quoted/negative contrasts. Pinned native result with original source and typed spans. |
| Scoped replay and clearance | replay -> branch view, source/staged result, authenticated receipts, _Consumer | Exact case plus false-pass mutations: different day/customer/card, absent condition, same-time sibling, ambiguity. Identity count, role and clock checks. |
| Retry / reassessment | Replay receipt and knowledge owner | Repeat original after correction, conflicting immutable envelope, fresh allowed local reassessment vs stale/denied, unchanged old view and provider bounds. |
| Independent grading | Native runner consumes actual graph/result, exact branch receipts and separately loaded expectations | Full denominators, lineage, known-state floors, empty/unavailable mutation, bad values and wrong witness. |
| Identity and gate | Canonical identity checker for affected fields | Behavior-named Python and JSON surfaces enrolled, field-aware mutation tests. |

The old runner reported identical live and fallback graphs with 7 entities,
1 relationship and 5 facts. Controlled contrasts reproduced obsolete
default reads on retry, plus wrong-customer/date acceptance. Preserve both
as regression targets. No rollout, durable migrations, new model, or new
workflow required in this fidelity slice. The existing static workflow owns
identity hygiene. Direct-class tests are exercised locally on Python 3.12
with the pinned model inventory and author corpus. This is local evidence.

## Delegation

| Owner | Role | Scope |
| --- | --- | --- |
| graph_construction_preflight | Read-only | Direct class and authority map, gate and test inventory |
| graph_source_proofs | Sole writer for source | Typed evidence forms, source and qualification, authorized proof binding |
| graph_replay_state | Sole writer for replay | Context, watermark, recovery, group admission |
| Coordinator | Sole writer for composition and scoring | Eval expectations, matching, native runs and checkpoint |

## Integrated checkpoint

The direct native preview passed the required incident gate. It admitted B-23's
separate 11:00 booking with the exact heading and operative clause, preserved
B-22's 10:00 predecessor and 14:00 head, and retained the two observations with
one forwarding link and distinct Linh speaker claims. Both branches passed.
The preview exposed and led to fixes for intra-group duplicate entities,
missing subordinate date provenance, and release selection across historical
effective remainders. The core and replay writers own focused failure controls.

An integrated check passed 500 focused tests with warnings as errors before
the final replay guard/refinement. Required reruns are limited to files and
bindings touched by the Level 1 prototype. The frozen exact native evidence,
final test results and independent review will be recorded below.

## Initial independent review

The implementation-only diff was frozen at
`bf67e3d4b89d9db4ec105cbbd0ccfef503d974899c9ba8f18913c104df851fd6`.
The first real Stanza pass verified the incident package and both branches.
The full focused local matrix passed 500 tests on that candidate.

The scoped replay review reproduced three P2 failure families on the same
direct class and controlled input. A restricted reassessment could borrow
ordinary context authority, and grants aliased two outcomes of the same
receipt prefix. A new competing card could leave an older signoff eligible.
An authenticated booking correction naming the wrong asset could update
the head, and a mismatched date could leave a scalar without its pointer.
The reviewers also required prior-source/evidence caps, a B-23 carry-forward
witness or exact refusal, exact card and forward grading, bounded branch
evidence deltas, rejection of competing times, and roster pin coverage.
All fixes stay within the approved prototype and keep the user corpus gold
and original branch bytes intact.

## Verified native outcome

The final implementation and eval diff SHA-256 is
`1bd9c19b22e84db870c80f74ae49987b403bf51dbbfddb3b20c1e026ccf2fa8b`.
The native command used Python 3.12, the existing English Stanza profile
and pinned model assets through `run_belief_world_evals_native.sh --world
vineyard --language en --backend fallback`. The saved report
`/private/tmp/memorii-vineyard-replay/stanza-graph-construction.json`
has byte digest
`0021d3f5097941ef163b0a587672fb9c42194a7fe8243197cdbbad351541831c`
and evaluator/extractor digest
`937e7d3320d3afed31c9dcc256f79526ea4e7ca0fb897f8cd9f1718838444d01`.
The source prefix and all four source/gold/attestation pins match the approved
corpus. The CLI exited 0. It exercised 27 unique direct-class deliveries,
81 simulated attempts, and zero live attempts. The local gates passed 511
focused warning-as-error tests, Ruff on changed Python files, targeted
Pyright on the core proof, replay, direct runner, grader and new grader/source
tests, the canonical identity scan, and Git diff verification.

The gate matched 20/20 incident evidence checks, 9 graph entities, 6 graph
relation meanings and 6 graph facts. Attributed matches are separate.
Five intended belief and five known-state unknown checks passed, with
no forbidden effects and two wider unknown floors deliberately deferred.
B-23's strict date and assignment have their source proofs, and the
unchanged follow-up certifies the exact independent prior with no mutation.
The question reports pending without a graph write. The signed branch
clears only both conditions on the authorized E-41 booking and card.

Independent delta review rechecked the exact same-source different-view
grant, scope-limited reassessment, alternative card, and unavailable or
over-cap prior reads. It proved that wrong asset and day no longer change
either half of B-22's correction, while original and current reads stay
separate. Removing the earlier B-23 source clause leaves the exact same
later envelope unresolved with its reason. Independent grading now rejects
a contradictory time, wrong or foreign card, extra question claim,
dangling quote/origin, changed frozen input and bogus preservation witness.
No residual required conformance findings remain for the local slice.

`remaining_validated_p1_p2: []`

## Next Action

The user can run the separate live Luna comparison when ready. The existing
Mac launcher uses the same direct class, reference and local proof profile.
Use a new output name to preserve the archived live baseline:

```zsh
/private/tmp/memorii-vineyard-replay/run-live-booking-revision.sh \
  --model gpt-6-luna \
  --output /private/tmp/memorii-vineyard-replay/live-graph-construction.json
```

Live transfer evidence and the next world are not part of the completed
local implementation and native verification.
