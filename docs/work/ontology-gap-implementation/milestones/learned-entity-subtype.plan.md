# Create and use a learned entity subtype

- Order: 5. Status: active at Level 2. Baseline: `d50221e8b9e1b76b52621a7d8cfb95bc537beac8`. Candidate head pending.
- Requirements: partial OLE-01/02/03/04/05/06/08/11/13.
- Dependencies: generic grounded candidate and owner selection path. Freeze a real subtype witness and how its identity, protected use and exact type-registry version are proved.

## Readiness and ownership

The approved behavior is in [Learned Ontology](../../../design/learned_ontology.md)
Sections 4, 6, 7, and 8. Use the existing owner lifecycle on
`codex/durable-delivery-implementation` and PR #126. The clean baseline ran
179 corpus, runtime, recurrence, and learner checks under Python 3.12
with warnings treated as errors. Preserve parallel release and integration
work on the shared branch. The read-only mapper traces installed callers,
and one writer owns production code and tests. The coordinator owns this
packet, the manifest, and hosted verification.

The baseline [PR Gates run 46198910820](https://github.com/nrag/Memorii/actions/runs/46198910820)
reports a Benchmark Contract Tests failure at the private-import architecture
check. Its nine reported entries are in parallel v8 recovery paths. Keep the
full gate and report the exact M5 revision result. The older M4 closure run
failed the same check in five of those recovery paths.

An owner-authored, source-grounded subtype is a permitted no-key route.
The required outcome is a protected read that distinguishes the subtype
through an existing relation and preserves its parent's entity identity.
The paired evaluation must exercise the existing writer and reader on two
withheld positives and preserve parent behavior. Record the new operation,
type declaration, catalog and registry version, replay, and protected read
coordinates in the binding ledger as their exact contracts are frozen.

## Installed witness and validation matrix

The work witness is `StaffEngineer` under `Person` using the packaged
`reports_to` predicate. A direct assertion such as `Staff engineer Ada
reports to Bob.` supplies explicit type and endpoint evidence. The typed
owner submission uses retained evidence and the current agent-local
catalog parent. The prior selected learned relation stays in the child
catalog unchanged and supplies the same-scope rollback target. The subtype
inherits the parent identity and interpretation of `reports_to`. Distinguish
the type with evidence pinned to the catalog registry at fact commit.
The household witness remains the packaged bill-date workflow on both
installed bindings.

| Acceptance | Discriminating result |
| --- | --- |
| Paired work trial | In two withheld sources with distinct subjects, both isolated arms commit and read the same broad assertion with the expected endpoint roles. Only the child's protected read carries the exact subtype proof. The alternate source title maps to the same subtype and reuses the ordinary Person identity representation. |
| Evidence and scope | Check quote, report, hypothetical, ambiguity, correction, misleading type, and unauthorized evidence. Failed or unavailable evaluation and explicit rejection leave the selected version and facts unchanged. |
| Owner activation | Preserve distinct authoring, evaluation, approval, and selection. The exact parent, registry digest, and durable replay receipt carry through reopen. Read scope is derived from host authorization. |
| Inherited and historical reads | The selected child preserves the existing relation inventory and protected write/read behavior. Roll back to the prior selected ancestor and check the historical typed fact against its pinned registry, including suppression and peer-agent denial. |

The focused acceptance reviewer confirmed that a missing broad parent fact
would invalidate the subtype trial, and that a packaged version installed
in another scope would not establish a valid rollback target. The source
and replay authority must stay active independently of model availability.

The implemented identity inventory adds proposal wire version 3 with
`add_entity_type`, catalog version 2 with `entity_type` and
`type_registry_digest`, and paired bundle version 2 with explicit `parent`
and `candidate` arms. Old relation proposal, catalog and paired bundle
serializers retain their original bytes. The ordinary writer records a
`subject_subtype` proof only for an eligible direct user assertion under
the selected registry. Protected recall resolves the exact historical
catalog and uses the existing fact and source grants. The graph continues
to use the `Person` identity representation. The 176 focused domain and
read checks passed, as did whole-package Pyright. The installed lifecycle
witness is running. The separate direct-title variants preserve the source's
Person mention and endpoint roles. Canonical IDs include source authority,
so IDs minted in isolated stores need not match across stores.

Focused review identified a missing historical parent join. The subtype
lookup now verifies the immediate same-scope learned parent and unchanged
relation inventory, including metadata-only reads. The paired veto now
asserts the ordinary writer's specific proof denial. Both isolated arms
check the protected endpoints against their own committed Person identity
and the retained name evidence. A focused test checks the two source title
spellings and missing or substituted parents. The final installed run and
packaged household regression are underway against the frozen candidate.

The first installed run passed all ten paired cases and committed the typed
fact through ordinary replay. Cold generic recall then waited on an
exclusive file lock while its protected snapshot held a shared lock. The
stack traced the second acquisition to lazy initialization of the native
checkpoint signature verifier. The baseline recovery architecture repair
passed the module in a disposable archive. Its Pi and OpenClaw macOS
startup failures reproduced unchanged on the clean v8 baseline. The
household wheel passed before the cold-recall repair. The active writer
owns the verifier fix and the installed reopen discriminator.

The cold-recall fix reads existing checkpoint verification material
without an exclusive lock or key creation. A focused store test covers an
absent key, a cold verifier inside a shared read, and a corrupt key. The
repaired generic runtime reopened an actual retained approved subtype
and returned its protected proof. The focused regression set passed 97
tests with Ruff and Pyright clean. A targeted review found no remaining
P1/P2 issue in the lock repair. The complete installed and packaged
work and household witnesses are in progress on those bytes.

## Execution boundary

Reuse `EntityTypeGapSignature`, the existing typed entity registry and
`LearnedRelationRuntime` selection owners. Add one closed subtype edit
with one registered parent, distinguishing evidence, bounded aliases and
registered identity policy. Preserve compatible parent capability lookup
and exact type-registry authority through validation, writer, fact history
and protected read. Freeze serialized operation/registry compatibility and
rolled-back selection behavior. Existing IDs and facts are not reclassified.
Unknown codecs, roots, identity algorithms, parents and scopes fail closed
under the existing unsupported-capability boundary.

## Acceptance and verification

- Evaluate and approve a subtype-only edit. Verify inherited compatible
  read/write use after reopen through an existing relation, with a fact
  that demonstrates the subtype's independent identity. No relation edit
  or change to the parent's semantics.
- Reject collisions after normalization, multiple or unknown parents,
  incompatible identity, wrong scope and unsupported capability. Exercise
  a parent-compatible case and a disallowed sibling. Denied requests have
  no state changes or evidence disclosure.
- Show version-pinned replay, owner rejection and rollback with unchanged
  eligibility of historical reads and zero peer-agent disclosure. Verify
  the packaged registry and previously learned relation remain readable.

```sh
python -W error -m pytest -q -p no:cacheprovider \
  tests/unit/core/semantic_ingestion/test_default_catalog_corpus.py \
  tests/unit/core/semantic_ingestion/test_default_catalog_runtime.py \
  tests/unit/core/semantic_ingestion/test_coverage_recurrence.py \
  tests/unit/core/semantic_ingestion/test_learned_relation.py \
  tests/integration/test_scoped_context_production_binding.py
```

Close with installed subtype evidence, current gate and compatibility
results, field-aware identity checks and focused review. Record which
broader requirements remain partial or deferred in the index.
