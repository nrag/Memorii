# Design memory from observations

- Work ID: memory-from-observations
- Work type: design
- Delivery fidelity: Level 1, deterministic direct-class prototype design
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: None
- Related WorkPlans: [General graph extraction](../extraction-runtime-design/general-graph-extraction.design.plan.md), [Planned event target extraction](../extraction-runtime-design/planned-event-target-extraction.implementation.plan.md)
- Canonical inputs: [Memorii spec](../../design/memorii_spec.md), [storage](../../design/memorii_storage_details.md), [events](../../design/event_model.md), [implementation rules](../../IMPLEMENTATION_RULES.md), [temporal retrieval](../../design/semantic_temporal_retrieval.md)
- Expected outputs: a bounded design and evidence for useful capture, revision, recall and inference across multiple memory jobs

## Objective

Define what extraction contributes to a memory system that can answer later
questions about people, work, time, preferences, decisions and change. Give
implementation a bounded prototype path and evals that measure usefulness
independently of one-note complete graph scores.

## Completion contract

Record a stable acceptance matrix, relevant current paths, a realistic
authority boundary, a bounded feasibility check, and independent review.
The design must be actionable from repository files, preserve core memory
boundaries, and have no unresolved validated design gaps at Level 1.

## Scope

Design only. Start with a deterministic direct-class prototype using isolated
fixtures, structured requests and typed evidence. Design for multilingual
inputs. Evaluate English and Spanish first. Durable production rollout,
provider calibration, host integrations, final compatibility and production
review require separate operations. Keep the user-edited benchmark design
and the earlier extraction work intact.

## Problem definition and design

Users need memory to support follow-through, decisions and grounded knowledge
over multiple notes. Extraction metrics diagnose source-level structure but
do not decide whether that structure improves a later answer. The canonical
draft maps six jobs to the evidence and domain authorities needed for recall.
The initial review freeze was
`a318084d21413b64600b11154543c17d03b09bde5c46d057d3683e14892647b9`.
The revised whole-design freeze is
`ecd64bdaf049c14855a2f46a8427561fefd70c30d4a61274d6cdefa754aa3b1d`.
[Canonical design](../../design/memory_from_observations.md)

## Requirements and verification ledger

| ID | Requirement and source | Acceptance and priority | Status |
| --- | --- | --- | --- |
| MFO-01 | Source-bound capture and candidate/qualified separation, spec and storage | Source and negative-member checks at extraction, must | Specified |
| MFO-02 | Time-aware upcoming and historical memory, user and temporal design | Rescheduled, canceled and boundary checkpoints, must | Specified |
| MFO-03 | Follow-through and commitments, user and execution boundaries | Explicit versus offered, handoff and open/terminal demonstrations, must | Specified |
| MFO-04 | Evidence-based knowledge and revision, user and spec | Evidence, copies, alternatives, corrections and outcome controls, must | Specified |
| MFO-05 | Identity, attribution and calibrated uncertainty, spec and trust | Distinct subjects, assertion classes and no unsupported certainty, must | Specified |
| MFO-06 | Scoped cross-domain recall, storage and preference/execution ownership | Domain holder, provenance, history and revocation checks, must | Specified |
| MFO-07 | Benchmark usefulness and stage attribution, user and benchmark isolation | Paired chronology and fixed outputs before scoring, must | Specified |

## Constraints, existing paths and alternatives

Existing entrypoints remain the source-candidate class and the authorized
provider or domain-level read. The prototype can use existing controlled
typed fixtures to isolate domains. It does not translate unverified
candidates into truth or execute derived actions. See the design for exact
ownership, time, independence, alternatives, operational limits and
verification. No corpus authorship, production changes or live runs are
expected for this design operation. The acceptance procedure is deterministic
under Python 3.12 and a fixed source clock, independent of Docker as a runtime
requirement. The feasibility test install uses the existing offline image.

## Identity and coordinate hygiene

| Surface | Classification and enforcement |
| --- | --- |
| `memory_from_observations.md`, WorkPlan directory | Behavioral design/document names |
| `MFO-01` through `MFO-07`, reviewer and freeze coordinates | Planning and traceability only |
| Direct-class runner, journey labels and report fields | Proposed behavior-derived fixture and testing identifiers. No new production API, CI job, persisted schema, command, catalog identifier or workflow pin in this slice |
| Existing source, entity, claim, evidence, scope and event IDs | Retained existing typed behavioral IDs. Fixtures use opaque IDs supplied or resolved by the runtime, with no requirement coordinates in namespace values |
| Read decision and evidence roles | Proposed in-process typed behavior with no durable identifiers. The adapter validates its closed roles and typed subject/evidence refs |

Verify future fixture/report shapes field by field. Mutate source, scope,
entity and evidence references to planning tokens and reject at the owning
typed boundary. Carry traceability IDs only in the scorer's requirement
mapping. Test legitimate behavioral numerals, dates, opaque IDs and existing
protocol versions as positive controls. Assert the runtime does not import
the scorer or receive oracle fields.

## Baseline and delegation

Working checkout is `extraction_evals` at `5397b2f4`, with pre-existing
uncommitted extraction edits and experiments. Design files have a single
writer. `memory_contract_mapper` traces runtime and trust boundaries.
`memory_evidence_mapper` traces eval and feasibility evidence. Both are
read-only and scoped away from live calls, Hermes and sealed tests.

## Feasibility evidence

The two mappers confirmed the candidate/claim boundary, explicit authority for
preferences and execution, narrower existing use of origin lineages, and the
need for an upcoming filter separate from assertion validity. A controlled
ranking witness flipped a relevance tie by swapping opaque claim IDs despite
different source trust inputs. This is evidence about the general relevance
ranker when both items remain eligible. The directory path checks authority
separately. The evidence mapper ran ten related offline tests successfully.

Coordinator installed-wheel probe passed twelve cases covering source-bound
candidates, temporal and scope filtering, current-state revisions, preferences,
execution status, and origin independence. The existing admitted open-graph
fixture failed before a runtime context projection was produced. A baseline
checkout reproduced that same failure at test_open_graph_read.py line 55 on
`5397b2f4`. This is an existing fixture dependency in the offline environment.
The first prototype can use typed fixture assertions plus proven domain reads.
Any installed open-graph integration claim requires fixing or explaining the
existing failure in the implementation operation. The tests verify components,
not the unbuilt interpretation or composition path.

### Read owners checked

- The class calls StanzaOnlyLunaTransport and binds source coordinates with
  create_stanza_only_candidate before any read-time interpretation.
- MemoryEvolutionService.retrieve consumes the existing MemoryQueryRequest,
  with authority and quote verification held outside its relevance ranking.
- The graph observation and execution contracts distinguish valid_at from
  system_as_of. A source-state event coordinate binds one source mention.
- PreferenceService.select_confirmed checks holder and distinct retained
  evidence. MemoryPlaneService.query_runtime_memory owns scoped episodic
  queries. DecisionStateService.get_decision supplies a typed record whose
  evidence sources still need scope and quote checks.

## Review and remediation ledger

The first cohort independently covered specification, correctness and
testability on the initial freeze. No validated P1 or P2 product defect was
found. The following Level 1 findings had determinate conformance or evidence
corrections. Duplicate findings across roles share one remedy.

| Review family | Disposition and revised proof |
| --- | --- |
| Effective time and recording cutoff | Confirmed conformance. Fixed prefix plus current authorization and same effective date before and after late correction. |
| Occurrence identity, scope and exact citation joins | Confirmed conformance. Scoped fixture or owner binding, deterministic request, unresolved name-only case, explicit ID positive, and grant/digest/span checks. |
| Episode and decision-rationale paths | Confirmed conformance. Named input owners, exact source joins and explicit positives/negatives. |
| Bounded conflict visibility | Confirmed conformance. Require a completeness signal and test the excluded thirteenth conflict against an exact-cap positive. |
| Comparable outputs, substantive positives, and leakage | Confirmed evidence action. Keep retrieval and interpretation comparisons separate, score typed conclusions and citations, require multi-note improvements against no-history controls, and permit typed fixtures only as explicitly labeled evidence. |

All corrections are in the revised freeze. The worktree's previous extraction
and documentation edits have no changes from this design operation.

## Outcome and retrospective

The spec auditor, correctness reviewer and test reviewer each cleared the
revised freeze for the bounded Level 1 prototype. No unresolved validated
design gaps remain at this fidelity. The cohort verified scope, temporal
and identity semantics, domain handoffs, and evidence requirements. All
seven requirement rows agree between the design and this plan. Relative
links and whitespace checks passed. No product code, release checks,
live model run, Hermes path or sealed test set changed during this design.

The next operation is a separate implementation WorkPlan for the direct
prototype. Its lowest-cost first slice is one chronological example of
useful knowledge inference, with a source duplicate, a genuine independent
observation and a matched no-history control. Use the same stages and scorer
to extend to the other named jobs. Qualification and live quality remain
separate evidence, and the admitted open-graph baseline fixture still needs
investigation before making an integration claim.

Carry the final reviewers' implementation notes into the corresponding
tests. Map citation coordinates using their owner-declared units and check
an accented-text prefix before the quoted span. Require current committed
status for an accepted episodic case even when the query excludes candidate
rows. A historical fixture prefix must capture when owner evidence first
became qualified as well as when its source was recorded.
