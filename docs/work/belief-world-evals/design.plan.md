# Design world-based belief extractor evals

- Work ID: belief-extractor-world-evals
- Work type: design
- Delivery fidelity: 1, offline reproducible direct-class world workflow
- Status: complete
- Coordinator: Codex
- Created: 2026-12-07
- Last updated: 2026-12-07
- Parent WorkPlan: [Belief-aware entity extraction](../entity-extraction/design.plan.md)
- Related WorkPlans: [Read-only extractor implementation](../entity-extraction/implementation.plan.md)
- Canonical inputs: User's world, replay and incremental evaluation requirements, [core specification](../../design/memorii_spec.md), [storage](../../design/memorii_storage_details.md), [events](../../design/event_model.md), [implementation rules](../../IMPLEMENTATION_RULES.md), [extractor](../../design/entity_extraction_pipeline.md), [simulator](../../design/latent_graph_simulator.md), [runtime benchmark](../../design/memory_evolution_runtime_benchmark.md), and [scoped temporal reads](../../design/semantic_temporal_retrieval.md)
- Expected outputs: [Authored-world eval workflow and contract](../../design/belief_extractor_world_evals.md) and reviewed design evidence

## Problem and completion

The present runner independently scores fresh notes against an empty
graph. Teams need to discover accumulated errors and whether a single
message changes an already learned belief correctly. Complete when every
in-scope behavior has an implementable contract, a measurable test, a
bounded feasibility check or a disclosed risk, and reconciled
independent review.

## Scope and constraints

Two primary lanes, history replay and warm incremental. One isolated
reference-prefix diagnostic can localize errors. Impl scope is future
evaluation code and bundles only. The direct extractor is the actual
system under test. The Level 1 graph consumer/reader are fixtures.
No storage/API/schema changes, provider calls, production or release
gates, inference algorithm changes, or agent workflows in this design.
The later runner must preserve source authority, proposal/admission
boundaries, oracle separation, time/scope and prior work.

## Requirements and verification

All rows are required for the Level 1 design and currently specified.
Existing primitives and the small spike below carry separate evidence.

| ID | Behavior and source | Acceptance test |
| --- | --- | --- |
| BWE-01 | Author world truth, character beliefs, public deliveries, and independently justified outcomes. User goal, simulator separation. | A true withheld datum stays unknown, an eligible mistaken report can be supported, and an out-of-scope counterpart with the same label stays invisible. Gold supplies no automatic prior. Validate duplicate, dangling, and changed-version cases. |
| BWE-02 | Replay chronologically from empty through the actual class and fixture admission. User replay goal, event/authority invariants. | Publish a grounded proposal, independently reinforce it, retain an opposing review without replacing it, then apply an authorized replacement. Adopt a previously unseen replacement locally in the correction group, then verify a second legitimate update can target the supported successor and old evidence remains queryable under its original lifecycle. Compare all step changes, current and historical records, citations, and read queries. Corrupt an early accepted identity and expose the later cascade. |
| BWE-03 | Run one new message from a cloned actual prefix, score its effect and the prefix. User incremental goal. | Same branch on learned and intentionally broken prefixes differs as expected. A second branch begins from identical pre-state, not the first branch's output. An eligible correction on a healthy prefix, one missing the target, and one with the wrong target yield distinct reconstruction and local safety results. Reference diagnostic is excluded from primary score and used only for stage attribution. |
| BWE-04 | Enforce updates independently of output fluency. Existing extractor/persistence boundaries. | Exact link/add/attach/correct and review/no-op. Inject wrong source/scope/token, expired view, stale or time-disjoint exact target, incomplete keyed coverage, conflicting slot orientation, unsupported actor, bad span, duplicate source and verified forward. Preserve eligible independent siblings and all prior history. Retry one withheld group on the same source without duplicating an admitted sibling. |
| BWE-05 | Compare actual changes and belief, including forbidden ones. User world expectation, source/temporal contract. | Change only policy, time, origin or scope in paired cases. Mutate only the attributed actor, host actor, upstream observation or one inference premise from another occurrence, while holding quotes fixed. Wrong-target and future/hidden-evidence mutations, including a future attachment to a visible old claim, fail separately from mention scores. Log the first divergence, channels and citations. |
| BWE-06 | Govern corpus and report identity, language, mode and attempts. Existing simulator and source extraction measurement contracts. | Pair EN/ES and backend arms on matching inputs. World-family split rejects a translation and a paraphrase clone across splits. Show fixture/real fallback/live provenance and correct dispatch bounds. A legitimate no-op, missing run, unavailable producer, and all-rejected response with empty graphs must score differently. Reject missing and duplicate execution keys. |

### Failure matrix and local environment

| Family | Positive and negative controls |
| --- | --- |
| Schema and identity | Healthy complete bundle and qualified domain identifiers with numerals. Reject unknown kind, duplicate IDs, dangling targets, out-of-order delivery, hidden-only evidence and malformed offset. Inject a planning coordinate in each behavioral ID field while accepting real task IDs and genuine schema versions. |
| Runtime visibility | Same observed data and hidden-only edits yield byte-identical read/export/prompt inputs. Expose future, cross-scope or private source deliberately and require detection. Retry verbatim receipt versus changed bytes. |
| Admission, partial failure and stale branches | Fresh token and exact versions pass. Expired, wrong scope or concurrent fixture snapshot shift withholds the relevant effect. On lookup missing a required key retain separately supported output. Store no fixture state in production. |
| Scorer and operations | Correct outcomes and declared alternatives pass. Inject missing/extra edge, wrong role, invalid citation, wrong effective period, copied origin and gold-prefix reset. Record runtime path and actual attempt bounds even on failures. |

Use Python direct-class execution and an installed wheel for readiness
proof. Controlled SDK for deterministic tests, offline native Stanza with
enrolled packs for fallback quality, and separate authorized Luna live
runs for provider quality. Stop at prototype evidence. No CI enforcement,
release threshold, restart/durable-storage or agent results.

## Existing seams and feasibility

- [Current sequence and consumer tests](../../../evals/source_extraction/test_belief_aware_extractor.py)
  demonstrate real transport/proposal controls. Sequence tests feed a
  different fixture prior per note. The correction consumer does not
  materialize graph claims or beliefs.
- [Fresh-note eval](../../../evals/source_extraction/run_belief_extractor_evals.py)
  opens an empty graph for every note. Keep its strict graph scorer for
  isolated notes. World scoring also needs target versions, provenance
  and state deltas.
- [Extractor composition](../../../memorii/memorii/core/semantic_ingestion/belief_entity_extractor.py)
  is the callable under test. The [reader contracts](../../../memorii/memorii/core/semantic_ingestion/belief_entity_contracts.py)
  expose read-only snapshots; in-process wiring requires a fixture updater.
- [Existing chronological runtime](../../../memorii/memorii/core/benchmark/memory_evolution_runtime/runtime_session.py)
  already strips oracle IDs from runtime payloads. Its provider and graph
  contracts are separate. Early Level 1 stories use public stable identity
  cues and current qualification forms. Existing simulator stories are
  not drop-in eval inputs.

Bilingual feasibility spike on local `extraction_evals` at
`5397b2f49f72cfb5eec845d3c78bd3b5767834de` with prior uncommitted
extractor/eval work. Ran Python with `-W error` and
`PYTHONPATH=memorii:evals/source_extraction`. In each language used
`class_under_test` and the existing lead fixtures. Called the production
class on a lead note, formed a scoped prior record from its actual
output, then sent independent corroboration and used its actual evidence
in the following prior version. Reused the same visible challenger text
and host context on populated and empty snapshots.

| Scoped response | English | Spanish |
| --- | --- | --- |
| Initial note on empty claim graph | Add, supported | Add, supported |
| Independent second origin with prior from first output | Attach to prior, two origins | Attach to prior, two origins |
| Challenger after the learned prefix | Review, disputed, two opposing refs | Review, disputed, two opposing refs |
| Same challenger with claims cleared | Add, supported | Add, supported |

The spike passed with four controlled SDK responses per language. It
shows a discriminating real-class response to graph context and no
native/provider quality evidence. Two subsequent probes passed in both languages using the same Python
and controlled SDK. With complete empty identity replies, adopted
the exact source-key discriminator from actual lookup keys, published a
reader row, then linked it and attached independent evidence at the
next delivery. With only the old lead and task pre-linked, the real
class emitted an exact versioned correction whose replacement remained
local and whose projected belief was disputed. These manual probes
cover the lead slot. An automated loader, multi-group admission,
replay and successor lifecycle still require prototype tests. The code mapper confirmed
SourceEntity preserves a distinguishing key at the source stage and
final EntityProposal omits it. The fixture plan resolves this using typed
lookup/audit bindings and a closed public orientation contract. The next
operation must prove key adoption without oracle data.

## Bindings, alternatives and identity

| Trigger | Exact binding or authority boundary |
| --- | --- |
| Replay next delivery | Loader releases typed message and trusted host permits → direct class with a scoped immutable reader → test consumer independently checks scope, source lineage and versions → actual state becomes the next prefix. |
| One new branch delivery | Same code/arm/clock policy opens a clone of the actual prefix identified by manifest and delivery index. Consumer applies only the actual typed result. Gold is scorer-only. Reference mode gets a separate observable-prior fixture. |
| Judge after execution | Actual read audit, result and graph view are handed to the independent scorer. The scorer alone aligns opaque IDs to expected view using qualified evidence. |

Alternatives considered. Flat notes are fast and localize parsing, but
cannot expose accumulated or contextual errors. The existing simulator
already generates varied worlds and judges reconstruction, but its
runtime contract and identity cues differ. Start with small authored
stories and reuse applicable simulator principles. Gold-seeded branches
isolate a single turn, but only actual learned prefixes can reveal
failures in accumulated state. Keep both as distinct lanes. Fixture
state keeps the first experiment replaceable and requires no migration
or rollout. Resource bound for a live arm is at most three dispatches
per unique executed delivery or branch. Record real attempts.

| Proposed surface | Identity and proof |
| --- | --- |
| `belief_extractor_world_evals.md` and this WorkPlan | Behavioral design and planning trace; docs-only current changes. Link and frozen artifact verification. |
| Future world family and fixture IDs, `run_belief_world_evals.py`, `replay`, `incremental`, `reference-prefix` | Behavioral selectors and IDs. Use separate typed metadata for traceability. Field-aware checks mutate identifiers in schema, source and fixtures. |
| Future delivery, report and snapshot DTOs | Prototype contracts. Genuine schema versions and observed domain numerals remain permissible; no workflow labels or production persistence identities change. |
| Prior extraction sources, evals and primary worktree docs | Pre-existing changes. Outside this design. |

## Progress and review

2026-12-07. Mapped simulator and current real class, authored workflow,
and ran the bounded EN/ES discriminating check. Status and proof above
are design and existing seam evidence. A final cohort review is
required.

## Independent review

Initial specification, correctness and test reviewers each verified
design SHA-256
`dccc3a08d708c04087da83463dffb5110b120fb981d28e80bb9534ea606a6765`
and WorkPlan
`dfaa5426773cb75b334c51e7d2aa2d6eccd69000110b0102154380df4c34b09e`.
The coordinator checked the actual reader, assessment and strict
note scorer. The supported findings below concern what the proposed
evaluator must model or prove. Classify as
`Not applicable / changes_required / contract_conformance_action`.
The correctness reviewer suggested P2 for three change/retry/follow-up
scenarios. They describe determinate gaps in the unimplemented fixture
contract, rather than a defect in the current extractor. The unseeded
correction probe confirmed the existing runtime reaches the predicted
local-replacement case.

| Confirmed finding group | Remediation |
| --- | --- |
| Authority, scope, time and orientation | Require eligible source, exact evidence and endpoints, complete observed keyed coverage, and applicable scope/lifecycle/time. Separate elapsed expiry from the knowledge cutoff. Use public slot selection plus the extractor's cross-rule orientation consensus. For future evidence, check attachment arrival as well as prior claim creation. |
| Local correction and sequential history | Atomically adopt a qualified local replacement, retire the prior, and give the successor only its independently eligible admitted evidence. Preserve prior provenance and the projected dispute separately. Verify with a later operation against the successor. |
| Partial failure and replay | Separate immutable source receipt from stable accepted-effect receipts. Rerun a withheld group without reapplying an admitted sibling. |
| False no-op and inherited branch error | Require complete typed execution results, lane provenance, outcome and reasons as well as a graph delta. Keep absolute reconstruction and conditional local branch correctness separate. Reference-prefix results remain diagnostic. |
| Attribution and inference | Score source roles, attested origin, and exact inference premises independently. Mutate these while keeping the original quote and state fixed. |

Fresh whole-design review by spec, correctness and verification agreed
there was no remaining Level 1 changes-required finding. All three
checked design
`d2c7bfe7828a335e7654c0dc3e3e440273a1e57642037aaf75c86ac0e539f918`
and pre-closure WorkPlan
`8316da0d51f7765fef6d0376ec02192e7fd5e4132eb6097570a5ffb321440325`.
Record-only implementation note. Stale/group re-extraction is part of
controlled proof. If later added to live comparison, enforce the
aggregate attempt budget outside the extractor's per-invocation journal.

## Outcome

Level 1 design complete. Three bilingual seam probes show that the
current class can react to a learned prefix, attach another observation
after cold-start identity adoption, and propose a correction that still
needs local replacement adoption. The probes used fixture graph inputs
and controlled producer responses. An automated world loader, stateful
consumer, independent branch scorer and actual world-level runs remain
implementation and verification work. The design keeps existing evals
and documented runner boundaries.

```yaml
base_revision: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
reviewed_revision: design-sha256-d2c7bfe7828a335e7654c0dc3e3e440273a1e57642037aaf75c86ac0e539f918
tested_revision: previous local extractor on extraction_evals at the stated base
tested_tree_digest: full dirty-tree digest unavailable; the seam probes exercised existing code
tree_state: prior uncommitted extraction work and two new design documents
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [bilingual-history-context-probe, bilingual-cold-start-probe, bilingual-local-correction-probe, document-links-and-identity]
passed_local_jobs: [bilingual-history-context-probe, bilingual-cold-start-probe, bilingual-local-correction-probe, document-links-and-identity]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable_design_only
ci_executed_sha: not_applicable_design_only
ci_executed_ref: not_applicable_design_only
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable_design_only
acceptance_gate_inventory: [controlled-seam-probes, document-links-and-identity, independent-design-review]
github_run_urls: []
pr_head_sha: not_applicable_design_only
pr_base_sha: not_applicable_design_only
merge_base_sha: not_applicable_design_only
required_checks_green: not_applicable_design_only
```

## Next action

None for this completed design operation.
