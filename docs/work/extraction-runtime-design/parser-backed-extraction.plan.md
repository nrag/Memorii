# Parser-backed multilingual extraction

- Work type: design
- Delivery fidelity: Level 1 for a read-only comparison before any production activation
- Status: draft proposal
- Coordinator: Codex
- Source of truth: [Semantic ingestion architecture](../../design/semantic_ingestion_architecture.md), especially Sections 3.2 to 3.10 and 4.4
- Baseline: `592a0c26`, including the [50-note graph evaluation](../../../evals/source_extraction/README.md#verified-results)
- Related work: [Bilingual extraction debug plan](bilingual-extraction.debug.plan.md)

## Objective

Extract the same typed entities and relationships from new sentence forms and
languages without enumerating those forms in production code. Preserve the
local, no-provider workflow and make Luna an explicitly enabled proposer for
the broader comparison. Keep the existing graph output used by the eval and
the distinction between source interpretation and authorization to write.

## Proposed implementation

1. Prepare exact source segments and select a local language capability. Its
   manifest names the tokenizer, parser assets, normalization, locale and
   calendar resources, and supported constructions. Preserve character offsets
   and the source's authorization and clock context. Missing capability or
   ambiguous language yields an explicit unresolved result for that segment.
2. Use GPT-6 Luna as the first proposer for the explicitly enabled comparison.
   Reuse the governed structured-output transport and define an extraction
   capability for the wider graph schema. Send one authorized source segment
   per request and ask for one bundle of typed entities, relationships, events,
   attribution, and exact supporting excerpts. Keep the model configurable and
   record the exact model release, prompt version, and actual attempts for each
   comparison. The existing Luna project-assertion capability covers owner,
   status, and deadline. Its scope stays distinct from the proposed graph
   extraction capability.
3. Independently analyze the same text with the existing Stanza and spaCy
   adapter contracts and their actual offline assets. Normalize dependencies,
   morphology, voice, and clause and quote boundaries to shared roles. Enumerate
   event and predicate spans from a source-only detector so an omitted proposal
   remains observable. Run the existing local temporal adapter for exact time
   spans. Resolve a relative expression only when the source has an authorized
   reference clock. Retain the expression and its attachment as candidate
   evidence when the specific date remains unknown.
4. Reconcile the independent results in Memorii. The typed predicate catalog
   defines endpoint types, directions, statuses, and required evidence. Check
   source spans, semantic roles, negation, conditional and quoted scope, and
   attachment to the right event. Dependency parses show structural evidence.
   Semantic labels also require source evidence for the predicate meaning and
   an exact qualified capability. Treat missing evidence and disagreement as
   unresolved. Preserve partial entity mentions when the edge is unresolved.
5. Start with the existing graph proposal API and a side-by-side comparison
   against the frames. A later governed profile can pass qualified typed
   operations to the existing compiler and writer through the normal admission
   boundary. The original deterministic bootstrap and existing stored schemas
   are the compatibility baseline for that later work.

### Location of language knowledge

Language packs carry model and tokenizer assets, normalization and UD mapping,
calendar and punctuation conventions, and any bounded vocabulary needed to
interpret raw linguistic features. The shared engine owns role validation,
canonical predicate direction, source spans, and write policy. Adding a label
to the predicate catalog should describe what it means and which roles it
takes. The local models supply evidence about which source phrases express
that label. A third language trial should install assets and native labels
and reuse the same graph and reconciliation contracts.

The current design specifies a parse-independent detector backed by
language-owned lemma and inflection manifests. Evaluate a source-only local
trigger span detector against that inventory. The current lexicon may help as
an additional signal during comparison. Making learned triggers eligible for
active promotion needs an explicit design delta and coverage for omitted and
unsupported events. Keep the detector's inputs independent of proposer output.

### Feasibility evidence and alternatives

An offline probe using the already installed spaCy comparison assets found
the lead actor in an English passive sentence and a Spanish sentence with a
postposed actor. Both had distinct source spans for actor, event, and Friday.
The dependency structures differed. This validates the input shape for a
shared role representation. Exact Stanza and Spanish resource bundles,
temporal attachment accuracy, and the semantic proposer remain unmeasured.

Moving the existing regexes into data files would preserve their dependence on
enumerated wording. A parser-only implementation locates clause arguments.
Distinguishing ownership, review, and assignment requires semantic evidence.
The original design provides a slot for an authorized remote proposer. Using
Luna in that slot gives us a way to measure candidate coverage before building
a separate local candidate model. The local evidence and validation paths
remain independent of the proposal. Any positive quality result applies to
the exact Luna release and prompt that produced it.

## Quality and acceptance

On the frozen corpus, compare typed entities with exact spans and event state,
relationships with ordered endpoints, exact relationship citations, and entire
graphs. Track latency and resource loading separately from extraction quality.

| Language | Exact entities | Directed relationships | Exact relationships with citations | Whole graphs |
| --- | ---: | ---: | ---: | ---: |
| English | 78/80 | 37/38 | 32/38 | 20/25 |
| Spanish | 77/80 | 36/38 | 27/38 | 18/25 |
| Total | 155/160 | 73/76 | 59/76 | 38/50 |

- Proposal parity target is no worse than these floors within each language,
  with misses and false positives shown by task. Keep the frozen exact quotes.
  Report separately when a different valid citation supports the same edge.
- Collect new graph-first cases from independent authors with unseen phrasing.
  Keep English and Spanish realizations of a graph in the same split. Compare
  the incumbent and replacement on that set. Gain coverage on new phrasing
  while preserving source-grounded precision, correct event status, and
  attachment. Include positive scope neighbors, valid abstentions, unknown
  roles, unwritten dates, and forbidden affirmative edges from quoted or
  hypothetical text. Require zero invalid output graphs in the comparison.
- Measure the source-only event inventory and proposal precision and recall
  separately. Feed fixed wrong-role, omitted-event, wrong-time, and
  wrong-polarity proposals to the reconciler. This exposes whether a decline
  comes from discovery or qualification.
- Four earlier challenge notes were rerun on `592a0c26` for diagnostic context.
  They yielded 11/13 exact entities, 4/6 directed relationships, and 2/6 exact
  cited relationships. They are regression inputs because their publication
  predates the candidate design. The generalization comparison uses unpublished
  cases written independently.

## Completion contract and next action

Level 1 design closure requires a runnable offline slice with real bilingual
parser evidence and independent qualification checks. The Luna comparison
then measures candidate coverage and qualified results on the frozen and
fresh sets under explicit provider authorization.
The later governed rollout includes asset manifests, scope and retry behavior,
and release evidence. The only new identifier here is a WorkPlan path.

Next action is a read-only comparison of real English and Spanish parser and
temporal evidence on a frozen ownership, action, and date-attachment slice.
Add fixed proposal inputs to isolate modeling errors from reconciliation before
collecting responses from the configured Luna proposer.
