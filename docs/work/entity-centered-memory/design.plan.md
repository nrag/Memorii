# Review entity-centered memory organization

- Work ID: entity-centered-memory
- Work type: design
- Delivery fidelity: Level 1, organization discussion
- Status: proposed
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Memory from observations](../memory-from-observations/design.plan.md)
- Related WorkPlans: [General graph extraction](../extraction-runtime-design/general-graph-extraction.design.plan.md)
- Canonical inputs: user-proposed entity, relationship, and task surfaces, the Memorii spec, storage and event contracts
- Expected outputs: a critique and a proposed logical model for user discussion

## Objective

Review raw source retention, entity characteristics, mention search,
sub-entities, relationships and work tracking. Explain how the existing
execution and solver graphs fit before selecting a prototype or storage
migration.

## Scope and acceptance

The [discussion draft](../../design/entity_centered_memory.md) describes
logical ownership, relationships and read projections. Approve core semantic
choices before designing the physical migration or claiming implementation
readiness. The prior recall-first prototype remains background. The current
request pauses moving into implementation.

The design must answer which source owns mutable facts and task state,
which entity and work identities are shared, how mentions can be read by
entity, and when observations inform separate execution or solver state.
Check the concrete alias, hierarchy, work-tracking, scope and evidence
counterexamples described in the design before a future final review.

## Baseline and constraints

The existing semantic contracts already have typed entity revisions, entity
mentions, claim states and source citations. MemoryEvolutionService supplies
entity subgraph and claim-lineage reads. The repository's SQLite design
already separates canonical authority from typed indexes and execution or
solver tables. The current work-state reducer derives continuation from
validated action history. It does not establish a general appointment,
due-date or external commitment table. These observations support reuse and
are not evidence that every proposed view ships today.

The execution directory has typed task-to-graph and node-to-solver links.
Mutable beliefs and scope-sensitive preferences follow their existing
owners. The prototype, prompt changes and unrelated design edits remain
outside this discussion operation. No database or public identifiers are
chosen. The logical surface names in the draft identify behaviors, not
schema version names or planning coordinates.

## Revision after user critique

Added discriminating cases for identity contamination, rule leakage,
cross-event inference, premature task closure, and automatic activation
from a quoted command. The execution handoff now maps specific writes,
relationships and status reads. It names the existing runtime start-task
entrypoint and memory directory mapping without claiming that they already
accept the proposed general task records. A managed verification request
gets a distinct task when the underlying commitment has a different
deliverable. The discussion draft still precedes schema design.

## Confidence and belief addition

Recorded the distinct extraction, identity, source, claim and inference
decisions and an explicit authority boundary. The proposed first prototype
uses typed reasons for read-time belief changes, with source and occurrence
deduplication, dependency invalidation and conserved scope. It keeps the
existing solver and semantic confidence owners separate. Added isolated
and chained evaluation controls for conflicts, copies, identity correction,
cycles, historical reads and action authority. Runtime scoring and any
durable belief contract remain design work.

## Extraction interface

Added a [prototype contract](../../design/entity_extraction_pipeline.md)
for message input, a consistent scoped graph reader and a typed, source-
bound change set. It defines proposal compilation, ambiguous or incomplete
read handling, the independent updater's authority, and separate class-
level evals for extraction, resolution and change planning. Physical
storage and live execution remain outside this design slice.

## Next action

Review the proposed ownership and identity rules with the user before
freezing a behavior contract or adding any schema, extraction, or task
projection changes.

