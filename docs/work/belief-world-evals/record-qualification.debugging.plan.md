# Qualify attested operational records in direct replay

- Work ID: direct-record-qualification
- Work type: debugging
- Delivery fidelity: 1, direct class and in-memory world replay
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Vineyard replay](vineyard-replay.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: [World eval contract](../../design/belief_extractor_world_evals.md) and Vineyard's existing source history
- Expected outputs: an opt-in record qualification lane and native replay evidence

## Objective

Qualify explicit service and signed release records using source and
actor checks that work across workspaces and record identifiers.

## Completion Contract

Preserve existing source validation. Prove an authorized record is
admitted and a question, unauthorized signer, changed target, or
invalid source cannot establish release. Rerun Vineyard alone on Mac.

## Scope

Direct class, existing replay consumer and authorized equipment job
records. Provider free-form ideas stay subject to existing independent
qualification. General open-text qualification, storage and Hermes
are separate work.

## Constraints And Invariants

Check exact source bytes, original occurrence, actor and scope before
independent qualification. Retain unverified open proposals for review.
The in-memory updater rechecks evidence and the pinned graph snapshot.
Level 1 covers this trial on native macOS. Production source integration,
persistence, and broader provider or language coverage are deferred.

## Identity And Coordinate Hygiene

The entity identity is the scope and exact equipment or document key from
the record. Predicate labels name observed record relationships. The source
occurrence, revision, digest and spans identify the evidence. Story titles
and expected labels have no runtime role. The independent-asset regression
uses `Q-802` and `WO-77` in a separate scope.

## Change Impact And Verification Closure

The core class adds optional whole-record qualification. The assessor
and trial replay consumer enforce the same extra actor check. The fixture
wiring enrolls trusted source metadata and the comparison checks the two
exact expected endpoints. Existing rule packs default to no records, and
existing evidence rules retain their prior behavior. Rollback removes the
opt-in forms and policy from the trial. No stored state requires migration.

## Production Entrypoint Bindings

The direct trial invokes `BeliefAwareEntityExtractor` via the extraction,
resolution, assessment and proposal stages, then uses the in-memory
replay consumer. Its source-of-authority registry is supplied by the
eval fixture host. No installed agent or production source is enrolled.

## Sources Of Truth

[Entity extraction contract](../../design/entity_extraction_pipeline.md),
[world eval contract](../../design/belief_extractor_world_evals.md), and
the versioned Vineyard source and reference under
`evals/source_extraction/belief_worlds/world_drafts`.

## Current State

The signed release and fitted-latch match reach the in-memory graph with
full citations. The opening history still lacks most of its graph.

## Assumptions And Open Questions

The fixture's actor and channel are trusted inputs to this eval. An
outside deployment must independently enroll the equivalent source
metadata. Source qualification for ordinary conversation remains narrow.

## Incident Or Symptom

The saved Luna run surfaced 64 relationships across opening and both
branches. None qualified. Stanza surfaced no signed-release relation.

## Reproduction Contract

Use the saved reference and direct Mac reports. The signed note has
exact bytes and direct origin but the calibration grammar cannot
recognize its release or grant stable keys for its endpoints.

## Timeline

- Saved live Luna and native Stanza trials produced empty opening and branch graphs.
- On December 10, the direct class added opt-in record qualification and the two native branches were replayed.

## Hypothesis Ledger

| ID | Hypothesis | Supporting evidence | Contradicting evidence | Experiment | Result | Status |
| -- | ---------- | ------------------- | ---------------------- | ---------- | ------ | ------ |
| H1 | The provider failed to propose a release | Stanza did not propose release. Three Luna sources were unavailable | Luna proposed the literal signing action on the signed note | Read saved per-member diagnostics | Coverage is incomplete, but qualification still stopped the action | disproved as sole cause |
| H2 | Clause grammar, identity keys and signer policy were missing | All 64 Luna relationships were unverified | The signed original was valid source evidence | Add scoped whole-record forms and replay the unchanged history | Same source now produces the two authorized edges | confirmed root cause |

## Root-Cause Statement

World replay used a controlled-clause profile as the only source of
semantic qualification and identity keys on provider proposals. These
record families also lacked explicit predicate and writer enrollment.

## Fix Strategy

Qualify opt-in, whole-document record forms against typed actor, source
class and exact original origin. Derive stable asset and card endpoints
from named captures. Keep the ordinary extraction route separate and
admit the resulting edges through the existing reader, assessment,
and replay consumer. A signed assertion describes what the attested
signer recorded. It does not establish unrelated release or delivery
completion. Other forms remain in review.

## Milestones Or Experiments

Diagnosis, scoped record wiring, targeted closure review, and native
replay are complete.

## Progress Log

- Baselines inspected, root cause isolated, and generalized record forms verified with alternate identifiers.
- Independent review found a wrong-pair acceptance condition in the comparator. The comparator and regression check now require the exact pair.

## Experiment Log

The saved Luna trace shows that a successful model reply can still
produce no qualified signing effect. Controlled replay with unrelated
identifiers establishes that the record lane is independent of a model
proposal. Native Mac fallback on the same Vineyard history and both
branches verifies the composed path with real Stanza. The scorer rejects
the two release effects when moved to another pre-existing equipment pair.

## Regression Proof

Before the change, the native replay admitted no graph facts. After the
change, opening admits one service relationship on two keyed entities,
the question admits no change, and the signed branch adds two facts on
the same equipment/card pair. The focused test suite covers unauthorized
actor and class, forwarded origin, changed bytes, question, negation,
future text, mismatched asset or card, draft, and the wrong-pair comparator.

## Evidence Log

- 136 focused tests passed with warnings treated as errors. Ruff passed for all changed Python modules.
- [Native Mac report](/private/tmp/memorii-vineyard-replay/native-records.json) records 27 source stages, a no-write question, and a matched signed release. Its evaluator and extraction digest `db0b5804ce5e0d4f80de10b83bf7ea43518243ac4f63436511f05867a90891b5` matched the working tree.
- The reference stayed at `6e76fc243e4000fe299ad30016d285e99c18d7668c173d42ab7285133b0f18eb`.
- The native run made zero live provider calls. Its 81 simulated failures exercised the Stanza fallback.
- [Live Luna report](/private/tmp/memorii-vineyard-replay/live-luna.json) from the Mac matched the fixed evaluator, reference, native profile, and input prefix. Its opening and both branch graphs were identical to native Stanza. The live run recorded 25 accepted replies and two indeterminate dispatches. All 65 ordinary Luna relationships that reached qualification stayed unverified. The three record-qualified relationships were admitted with no consumer withholds.

## Decision Log

Use host-enrolled record forms, rather than relaxing validation for
provider-proposed prose. Keep unknown effective time where the form does
not independently bind an effective date.

## Review Log

- Independent preflight confirmed missing rule, keyed endpoints and
  signer policy as separate requirements.
- Closure review found and confirmed the comparator wrong-pair defect.
  The exact-pair regression is verified. Product priority is not
  applicable. Disposition `changes_required` is resolved.
- `remaining_validated_p1_p2: []` for this bounded debugging work.

## Blockers And Limits

The trial enrolls English equipment record forms. It does not establish
open-text qualification or validate the full opening graph. The diagnostic
exits 1 with its report. The live call for the service territory was
indeterminate. The service-ticket call was also indeterminate, but the
enrolled service record was independently verified and admitted.

## Next Action

None for the record-qualification fix. Both native runs are recorded.

## Outcome And Retrospective

Strict source qualification verifies the signing outcome independently
of the model. Both incremental branch expectations pass. Future work on
general message quality must measure proposal coverage, semantic
qualification and admitted graph coverage separately.
