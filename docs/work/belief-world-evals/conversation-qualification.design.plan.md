# Design conversation qualification for world replay

- Work ID: conversation-graph-qualification
- Work type: design
- Delivery fidelity: 1, direct-class Mac prototype with replaceable replay and both real producer arms
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Belief extractor world evals](design.plan.md)
- Related WorkPlans: [Opening fact diagnosis](conversation-qualification.debugging.plan.md), [record qualification](record-qualification.debugging.plan.md)
- Canonical inputs: user direction, [entity extraction pipeline](../../design/entity_extraction_pipeline.md), [world eval contract](../../design/belief_extractor_world_evals.md), saved direct-class results, and unchanged Vineyard sources and reference.
- Expected outputs: [Conversation qualification design](../../design/conversation_graph_qualification.md) and independent design review evidence.

## Objective And Completion Contract

Define how the same direct extractor turns ordinary language into a
candidate, qualified source assertion, or proposed graph update without
depending on a world name, inventing identity or weakening validation.
Finish at Level 1 when requirements have concrete verification, affected
owners and fail-closed outcomes are explicit, and independent reviewers
agree no in-scope approval issues remain. Implementation and live runs
against a new candidate are a separate operation.

## Problem Definition

The user needs to tell a proposal omission from a validation or admission
failure. The existing Vineyard report collapsed these distinctions for
fact coverage. First live Luna proposed 57 ordinary opening relationships
in the current saved rerun, all with unverified meaning. Some expected
facts were never nominated. The scorer never credited a typed fact and
the reader could not turn unverified labels into scoped identities.

## Scope And Constraints

Design only. Preserve dirty working tree and all existing results. Same
direct `BeliefAwareEntityExtractor`, trusted envelope and reader, then
in-memory updater. Profile proofs and challenger examples are evaluated
in English and Spanish. No changes to Hermes, durable graph migrations,
developer access to private API keys, provider budget policy, or release
qualification. Language packs may nominate open meaning. They cannot
grant source authority or canonical identity.

## Requirements And Sources Of Truth

The canonical design owns CQ-01 through CQ-05 and their source/graph
contracts. Governing sources are `memorii_spec.md`,
`memorii_storage_details.md`, `event_model.md`, `IMPLEMENTATION_RULES.md`,
`entity_extraction_pipeline.md` and `belief_extractor_world_evals.md` in
repository-precedence order. The exploratory conversation edits from the
paused debugging round are experimental evidence, not normative sources.

## Existing-System Analysis And Feasibility

`extract_source` already marks binding and qualification, and
`resolve`/`assess` already enforce a scoped reader and authority policy.
`make_session` currently gives the prototype a calibration qualification
profile. The open adapter limits literal proposals to grounded ISO dates.
The old scorer compares a typed latch-card edge but initializes matched
facts to empty. The retained live and fallback reports share their original
reference and source prefix. Controlled experiments in the debug turn
proved literal declarations can reach the existing reader, and proved that
bare sentence matching wrongly admitted a draft and let two approved actors
claim the same badge. These are counterexamples for the design, not fitness
evidence for a broader implementation. Read-only report inspection is the
feasibility check for stage-by-stage diagnosis.

## Authority, Interfaces And Change Impact

| Surface | Owner, observable trigger and proof |
| --- | --- |
| Direct class | Existing extractor receives exact authorized message plus existing reader. Controlled stage trace and equivalent `extract` result. |
| Provider and analyzer | Existing Luna transport, Stanza fallback and process-level analyzer. Verify separate primary, fallback, and local validation routes and provider counts. |
| Semantic proof and identity | Source qualification and resolver. Proof recipe validates exact typed roles/scope and never grants identity. Verify conflict, unbound or no-rule output. |
| Belief and graph | Existing assessor, exclusive replay consumer and typed before/after graph snapshots. Verify no-op, denied write, correction target/history and stale or retry conditions. |
| Reports | Existing direct eval entrypoint. A scorer-only typed expectation changes its score on semantic mutations and has no runtime import or authority. |

The Level 1 demo chooses opt-in profiles and in-memory replay rather than
introducing a new installed route or durable schema. A later persistent
format requires its own design, migration and compatibility check.

## Identity And Coordinate Hygiene

| Surface | Proposed identities and verification |
| --- | --- |
| Design and plan | `conversation_graph_qualification.md` and this plan name the behavior. CQ identifiers are typed traceability only. |
| Existing in-process boundaries | `SourceMessage`, `BeliefAwareEntityExtractor`, and `EntityBeliefReader` retain their published names. New scalar kinds describe exact value types rather than story/requirement names. |
| Proof, roles and diagnostics | Behavioral semantic predicate labels and status names. Unknown labels remain candidates. Mutation denies planning-coordinate prefixes on typed IDs or predicates. Legitimate booking revisions, counts and time values remain allowed. |
| Reports | Existing direct script, source/report digests and versioned schema when exact scoring changes. Mutation of story or evidence coordinates cannot become a canonical identifier. No new CI gate, persisted key, hosted secrets, or packaging artifact. |

## Alternatives And Non-Goals

Compared prompt tuning alone, generalizing a whole-record grammar, a second
model judge, and independent bounded proof families. The design picks the
last option while keeping the prompt open. Contrary examples and trial
evidence in the canonical design govern when new proof families ship.
Automatic correction authority, organization identity guessed from scope,
and broad production approval are outside this plan.

## Verification And Attack Model

| Family | Positive, adversarial or failure evidence |
| --- | --- |
| Origin and ownership | Eligible message plus forward, forged/cross-scope identity, same display name, and badge collision. |
| Assertion and turn context | Fresh equivalent wording surrounding explicit statement versus question, quote, example, draft, negation, and contradictory update. |
| Literal and time | Correct numeric unit and precision, unsupported value/units, date boundaries, timezone/DST, same clock attached to unrelated entity, and stale revision. |
| Belief and derivation | Two originals, one forwarded duplicate, temporal constraint, unresolved cause, arithmetic premises absent and present. |
| Scorer | Source and object swaps, label-only spoof, evidence-role swap, invented known value, unknown and unscored separation, plus failure with a coincidentally empty graph delta. |
| Platforms | Mac native offline Stanza and controlled transport for implementation proof. Release-machine user's authenticated shell for fresh paid run only after candidate frozen. |

## Evidence, Operational Limits And Rollback

Design is specified and independently reviewed. Read-only baseline and exploratory
counterexamples are locally reproduced evidence for feasibility only. No
new runtime, rollout, or CI claim. Opt-in qualifier profile and scorer can
be disabled separately, with prior results still inspectable. Budgets use
the existing per-source provider attempt limits and one local analysis per
unique source/arm. Runtime stays fail closed on missing authorization or
snapshot.

## Progress And Decision Log

- December 10. Paused experimental fixes at user direction. Built design
  around explicit source semantics, independent identity and honest stage
  scoring. No further executable edits or run requests in the design pass.

## Review Log

The initial frozen design `8a2a2289f4d67e76e2af2f4ce9e0a2088ed176ec99b49fd6c2796dba5d135086`
and WorkPlan `fa80c65e636d9db3b90c5a4a5eb756fbcc25f4afd98de20c8d9e07abfd22b18d`
were reviewed by the spec, correctness, and test roles. Reproduced opening
coverage by matching same-source exact quote containment from both original
reports. This independently matched the 18/17/3 and 30/5/3 trace counts.

- Confirmed P2 readiness issue in supported nomination. Existing Luna
  literal restrictions and fallback filtering can omit common measurements
  and denials entirely. The new design names independent local nomination
  for the first three form families and requires correct/wrong/absent-hint
  evidence, preserving fallback and attempt rules.
- Confirmed `Not applicable / changes_required` authority and temporal
  clarifications. Bind qualified fields through the consumer, propagate an
  issuer-scoped identity key with versioned authenticated public enrollment,
  and separate observing a named revision from an atomic current-pointer
  correction.
- Confirmed `Not applicable / changes_required` verification and scope
  clarifications. Distinguish local discoveries, unsupported effects and
  raw evidence gaps. Add the carry-forward control, deny wrong-target and
  no-read variants, and freeze training and evaluation families. Retain
  eligible opposition as dispute evidence and defer new admitted derivations.

All three reviewers completed fresh whole-design review on design
`1a962ee8343189cfd6f55d2a99792bdfcff7eeb4baef66481cb81509d16d2ac1`
and plan `38991226d6c291ef04ef3038b2620d0dbac912d0e74119358490ae9c12453f06`.
Applied their bounded terminology correction distinguishing the existing
inferred proposal from factual admission. Final design digest is
`755fbf9211a0042ddac5eea283a342555946d20e4c8214c81e92a1fb51f3c392`.
`remaining_validated_p1_p2: []`. No required Level 1 design findings remain.

## Outcome And Retrospective

The approved Level 1 design separates open proposal coverage, source
proof, scoped identity, belief and admission, and evidence-aware scoring.
The first proof slice is deliberately finite. Opening graph quality,
fresh live provider evidence, and broader implementation remain unverified.
Exploratory edits from the preceding debugging work are preserved for
comparison. They neither replace this design nor form a verified candidate.

## Next Action

None for design. An authorized implementation starts with the scorer and
independently labeled opening evidence before expanding fact admission.
