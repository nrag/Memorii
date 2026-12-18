# Message retrieval and durable memory ownership

This refines the [retrieval trial](retrieval_first_memory.md) under
[specification 10.6](memorii_spec.md#106-retrieval-first-answers-from-messages)
and [storage 1.4](memorii_storage_details.md). Level 2 covers the private
operator and direct synthetic classes. A query about what was said and a
request to resume work have different authorities.

## Which work survives

| Request or artifact | Owner after consolidation | Required behavior |
| --- | --- | --- |
| Original messages | Existing source admission, spool, receipts and releases | Keep verbatim originals. A missing discovery index cannot block recording or authorized lexical lookup |
| Entity and semantic graphs | SemanticTerminalPersistenceService, MemoryEvolutionService and typed graph queries | Keep structured writes, lineage, temporal queries and corrections. Exclude graph creation, traversal and identity merging from message indexing and lookup |
| Ingestion and qualification | Typed discovery proposals enter one core projection qualifier. The synthetic adapter only proposes them | Build independently discardable Q&A and mention terms. A mention is a span with a proposed type, never a resolved identity. Relationship discovery and graph promotion are unnecessary here |
| Work in progress | Execution service, runtime journal and ResumeService | Keep task selection, execution nodes, dependency edges, durable statuses, checkpoint and restart |
| Active investigations | Task-local solver store, update engine and ResumeService | Keep the run mapping, frontier, revisions, unanswered questions and reopening. A message answer cannot close a branch |
| Old and new planning | RetrievalPlanner and one scoped message plan | Remove split domain enumeration, repeated question parsing and caller-specific transcript plan selection. Keep older read interfaces and their authority |
| Evolution and consolidation | ProviderMemoryService, MemoryEvolutionService and consolidator | Keep operation recovery, structured abstention, lifecycle and promotion separate. No evolution work is scheduled for a query or index repair |
| Experimental implementations | Direct evaluation and immutable replay data, with old code recoverable outside active discovery | Retire superseded local memory pilots. Retain distinct maintained extraction, world labeling, test and backend owners |

## One planner, different grants

1. Store the complete ordered domain targets in the existing intent policy.
   Preserve every existing plan exactly. Debug includes solver, episodic,
   semantic, execution and transcript in that order. Do not append a second
   policy inside build_plan. Provider prefetch keeps its existing query
   classification, committed-only filtering, visibility, revocations and
   reranker. Pass the same session, task and user scope to planning and
   filtering. Execution still uses build_plan and retrieve_runtime_context.
2. For an explicit message question, RetrievalPlanner derives only the exact
   raw transcript query from the normal answer intent, with caller scope,
   no candidates or added filters. Reject no transcript, duplicate, altered
   namespace, altered intent, altered scope or weakened flags. Use the canonical
   query constructor for equality. Bind the nonempty question, byte limit,
   declared budgets and deterministic independent parts to one immutable
   in-process plan. Preserve the whole query. Split at whitespace after a
   question terminator as in the existing reader. Limit independent rewrites
   without truncating the reader's parts. A plan grants no access.
3. The managed operator remains the only installed message-search root.
   runtime_operator authenticates the owner and creates an OperatorSearch.
   NativeSourceService.search under the administration fence binds enrollment,
   source, principal, generation, task, read grant and epoch. Plan before
   scanning with the same verified task, session and agent as capture_search.
   Carry the plan with the captured population to assemble_search, checking
   that question and limits still agree. Only search_native may rank this
   input. Preserve the receipt completeness check, single authorized cut,
   expiration, suppression, wire budget and final release recheck. No learned
   channel, graph fallback, egress, host route, credential or profile change.
   Recent recall remains a different operation with its own four-message
   limit and exclusion rules. Never promote that window to a complete search.
4. DirectComparison constructs the same plan before projection or model work
   on the visible synthetic prefix. Bind the case scope as an opaque local
   task coordinate, preserve language, branch, ordered versions and clock
   in the existing snapshot and projection identities. Use its parts for
   search and the direct reader. Only search_synthetic accepts trial scorers
   or proposals. Neither the request nor an index can select the other path.
   Preserve existing standalone function callers and their explicit rewrites.
   Pin behavioral inputs including the planner and qualifier in the runner's
   implementation digest. Changed behavior requires a new run directory.

## Projection and graph boundary

A synthetic adapter renders the existing private prompt, verifies its exact
rendering, requests through the journal and parses the closed transport
schema. Move the conversion of proposed questions and mentions into one core
owner beside message_records. Feed typed fields and the actual current
message and context versions. Do not import an evaluation package, prompt,
transport or semantic writer into retrieval. Reject invalid structure as a
failed generation. For well-shaped items require nonblank strings, one
literal occurrence with half-open UTF-8 byte offsets, exact prior references
without duplicates and integer confidence in 0 through 100. An ambiguous
span, future reference or invalid score contributes no terms. Keep the
independent valid siblings and original searchable. Apply the policy cutoff
at read time. Bind every prior version the generator saw even if uncited.
Version or cut mismatch, suppression and supersession invalidate dependent
terms and their statistics. Keep read-side revalidation for independently
formed rows. Empty output and unavailable projection remain distinct. Do not
change the prompt schema, confidence scale, dictionary of types or scorer.

Graph truth still requires governed semantic validation, lease, source
evidence, revision, transaction and lifecycle checks. The standard governed
factory uses its admission coordinator and reconcile method. It does not
construct the standalone MemoryEvolutionService. Keep its unavailable
result explicit. The test harness supplies that service and verifies its
separate graph API. Preserve its typed decision and rendering, provider
channel arbitration and work-state behavior. The older description of a
default legacy evolution writer is historical. Do not enable it. Preserve
promotion and consolidation at the execution and managed command owners.
A search miss, graph abstention or authorization denial never authorizes a
different lookup. An investigation or task transition remains explicit.
Deleting graph stores, disabling evolution on all writes or silently
redirecting host prefetch would violate those existing contracts.

## Selection within one request

Reconsider admitted evidence before issuing more searches. The frozen
comparison had all necessary originals among 24 candidates and no new
lookups. Do not work around the cap. Preserve the best independent ranked
hits when comparing complementary evidence. For learned reranking guard
the leading two fitting originals during ordinary diversity and incidental
reply exchanges. Respect distinct uncovered needs, required revisions,
complete-message and byte limits first. A necessary correction takes
precedence. Apply the same rule to all questions. Preserve the rank-only
control. A full candidate set alone does not prove support. If a
question part has only nonliteral similarity and no lexical or verified
index term hit anywhere in the admitted set, treat it as a possible search
gap even when a semantic backend returned arbitrary neighbors. With
room, allow the existing bound and anchored follow-up. With a hard cap
report the unresolved shortage, never dispatch above it. Keep the original
ranking and never count rediscovering the seed as new evidence. No new
language rules, business labels or prompt. The three product policy choices
are still open. Report gains and losses separately from interface parity.

## Retirement and recovery

Keep the frozen 30-question comparison runnable independently of historical
packages. Pin the original evidence alternatives, questions, two mutually
exclusive histories, model inputs, historical rankings and pointwise cache.
Evaluate only after collection. Keep development fixtures and identifiers
outside the runtime. Never use expected IDs to generate, rerank or select.
Compare at six whole originals. Preserve the original best coherent proof
precision and recall. Report the raw and enriched controls, full candidate
coverage and missing sets. No provider use or grading of the other worlds.

Retire the explicitly inventoried untracked decision, state, question,
projection, earlier reader and search pilots plus their launchers, including
untracked parts of pg_search only. Keep its eight tracked backend files.
Leave the unrelated object interpretation work and all tracked local edits
intact. Retain historical tests with their subjects. No active suite or CI
selection may depend on a retired module. Prefer a reversible local move
over destruction. Save an exact, private indexed archive outside active
discovery with relative paths, modes, byte lengths and SHA-256. Verify a
separate restore before moving originals. Never follow symlinks or replace
a destination. Stop on drift. Retain a recovery copy through interruption
and document rollback to a clean checkout. No unreviewed source bundles
are published. Keep references to old experiments as historical evidence.
No persisted data, registry, public protocol, approval or event changes.
Rollback the implementation as a unit, restore the archive for historical
research and use a separate run directory. Existing installations need no
migration or new permission.
