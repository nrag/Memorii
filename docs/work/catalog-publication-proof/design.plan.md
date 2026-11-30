# Bounded catalog publication verification

- Work ID: catalog-publication-proof
- Work type: design
- Delivery fidelity: Level 3, first production rollout
- Status: active, independent review in progress
- Coordinator: Codex
- Created: 2026-11-30
- Last updated: 2026-11-30
- Parent WorkPlan: [v8 release delivery](../v8-release-readiness/implementation.plan.md)
- Related WorkPlans: [catalog verification investigation](../v8-release-readiness/debug-catalog-cross-publication.plan.md), [managed Hermes launch](../managed-hermes-launch/design.plan.md)
- Implementation evidence: [scoped catalog implementation](implementation.plan.md)
- Canonical inputs: [durable publication and Tier A/B](../../design/durable_execution_and_solver_runtime.md#closed-publication-and-control-authority), [v8 catalog scope and budgets](../../design/v8_release_readiness.md#catalog-inspection-and-recall), and [storage contract](../../design/memorii_storage_details.md)
- Expected outputs: a reviewed scoped-proof contract and installed, bounded catalog browse and inspection on the exact current v8 publication

## Objective and decision

An authorized stock provider can browse or inspect the selected catalog under
ongoing publications from an independent process. The read verifies the exact
current catalog and grants and opens zero unrelated fact or transcript bodies.
The result keeps the existing response, precedence and release behavior.

On 2026-11-30 the release owner approved catalog-only authentication for
browse and inspection. Unrelated corruption may be discovered by full
verification instead of these reads. Apply this exception only to those two
managed v8 operations. Startup, explicit verification, exact recall, pending
intent reconciliation, epoch transitions and recovery authority retain their
existing complete verification obligations. The approved decision changes
the first-service detection boundary for the two operations. This packet
specifies how to meet it and is not itself implementation approval.

The baseline is `ec0b0aeba297975bf5662b12197d296cbdee8b46`. The debug
operation reproduced an unrelated BLOB scan before the scoped owner is invoked.
The named-generation guard and recovered provider pre/post checks can each
also initiate complete verification before or after the same tool call.

## Scope and completion contract

| Requirement | Behavior | Release evidence |
| --- | --- | --- |
| CP-01 | Bind every read to the finalized publication, exact signed manifest, generation, mode, schema, trust and current fence. Pending or quarantined state cannot release. | Normal older, current and prepared-head cases, both ordinary and named/replacement partitions. Exact or incomplete witnesses fail closed with no partial results. |
| CP-02 | Authenticate each selected record, payload metadata, and absence result before using it. Prove selection completeness for the exact child scope before choosing the base. | Full-snapshot oracle for browse and inspection, including selected attempt with missing pointer, missing/withdrawn grants, current pointers and inherited metadata. |
| CP-03 | Keep 4,096 candidate and 16 MiB decoded-input limits, account for proof work separately, and avoid unrelated row/body verification in the hook. | Installed 0/10,000/100,000 unrelated histories at fixed scope, exact-cap and overflow cases, with and without an independent publisher. Observe proof-node reads, selected rows and bytes, full verification calls, and release outcomes. |
| CP-04 | Preserve all authorization checks at entry and release, including independent custody and provider authority in recovered Hermes. | Stale proof, changed grant, changed session, generation changes, altered selected bytes, suffix and revocation cases. Repeat both hosts or provider entrypoints where the production scope requires them. |
| CP-05 | Publish the proof or make it unavailable at the same coherent publication boundary. Keep existing v8 data, public catalog grammar and exact recall wire schemas. | Fresh and staged v8, runtime and memory publications, authority and mode changes, restore/cutover, interruption before and after commit, downgrade refusal or compatibility in the declared support matrix. Verify a pinned installed wheel and white-box parity with the full verifier. |

Completion requires all rows on the same candidate plus separate reviews of
the governing amendment, implementation and evidence. The owner exception
does not allow reads during unresolved recovery or authorize a substitute
catalog or grant solely because metadata appears in a lookup table.

## Proposed authority and proof structure

1. Resolve the current finalized tuple under the existing compatible
   publication fence. Validate the current generation and data-side tuple,
   schema, mode, epoch and trust using the existing owners. A stale view may
   retry under the existing deadline. A prepared intent is unavailable to
   this read. Its normal recovery owner owns the full acquisition.
   Establish the local SQLite verification cookie on entry to the pinned
   scoped transaction and compare it on release in the same connection. Pin
   the partition identity for the transaction. Compare both data-side memory
   revisions with the signed revision vector before invoking the callback.
   The connection-local cookie is an observation of stability, separate from
   the portable proof. It cannot satisfy a full-acquisition cache.
2. Authenticate a bounded manifest preimage using the signed manifest digest
   in the exact finalized publication. Use the canonical payload commitment
   and a separately installation-signed current-record point projection for
   exact membership or absence. The point projection retains the canonical
   typed row digest and uses a domain-separated SHA-256 of the canonical
   encoded record ID as its key. The verified publication owner derives it
   from every current record, and verifies its row count against the signed
   manifest. Fixed-width path keys prevent a valid oversized unrelated ID
   from consuming another lookup's proof budget. Key the untrusted lookup by
   the witness digest and verify every node against its parent digest. An
   absent row is valid only after traversing the authenticated path to an
   empty child.
3. Verify payload metadata before opening or allocating a body. Check actual
   SQLite length/type and the remaining input budget, then hash the bytes
   against the authenticated payload digest. Decode into the existing typed
   record and enforce exact identity. Content, scope and provenance never
   derive from proof metadata alone. The existing catalog workflow still
   validates the grants, pointers, selected attempt and relation definitions.
4. Prove the first currently selected activation in the exact principal and
   agent scope, or its absence, against a separate ordered commitment of the
   existing verified selection projection. The existing unsigned SQLite
   index can locate witness data. Its empty SQL result does not prove absence.
   Commit every typed selected row in SQLite BINARY order by the three-field
   key `(principal_id, agent_id, memory_id)` using the canonical materialization
   key encoding. From the authenticated root, descend to the lower bound of
   the two-field prefix, retaining the smallest authenticated key at or above
   it and checking search bounds to the empty child. The result belongs to
   the scope only if the full key has the exact encoded prefix. A missing
   witness is a proof failure. Resolve the winning `memory_id` through both
   signed materialization roots and confirm its exact typed selected row and
   scope. Child pointer presence and selected-attempt presence retain their
   existing order and effect on scope. The workflow applies the same child
   grant check before locating the child pointer and bundle. Preserve each
   existing content-free outcome when child authority or records are absent.
   Base fallback requires proven absence of both child controls.
5. In a registered deployment, verify current independent seal, ordinary
   signed suffix, access and suppression gates. A bounded provider-authority
   equality proof must bind the exact inventory used at the sealed activation
   to this exact publication. Only carry a prior inventory digest across an
   ordinary writer family whose authoritative write owner proves that the
   inventory is unchanged. Any authority transition recomputes and publishes
   the new witness through its owner. Explicit receipt and live eligibility
   checks remain at release.

The recovered catalog integration acquires the existing custody lease and
keeps one compatible publication fence from currentness validation through
the scoped view, final access check and result release. Use a dedicated
catalog entry point for the two named tool operations. Its named-generation
read receives only a scoped view with current identity and typed proof checks.
Generic verification, exact recall and diagnosis keep the full-generation
guard. The recovered release uses current control, seal, suffix, suppression,
registration and the verified host binding. Compare the exact publication's
signed provider inventory digest with the sealed active inventory. The actual
fact and catalog visibility grants, child controls and selected records used
by the result remain authenticated through the point/range path. An authority
row outside the result and its current eligibility closure is unrelated for
this detection policy. Keep the live owner's full acquisition cache and its
full verification-position tracking separate from the scoped result.

The proposed independent projection commitment is a versioned, closed
installation-signed statement for the exact current publication digest. It
binds the current-record point root, ordered selected-scope root/count and, for the registered
case, authoritative provider-inventory digest. It uses a distinct signature
purpose authorized by the same current local runtime signer. The data-side
statement is kept outside the materialization digest preimage to avoid a
circular commitment. The canonical data remains the signed existing
materialization, underlying current typed rows and independent control state.
The proof may be rebuilt under full verification and confers no authority
after a publication, generation, key, epoch, layout or signed-object mismatch.
No scoped result primes the whole-partition cache or an ordinary write base.

## Participants and write integration

The physical repository owns the derived proof rows in the same SQLite
transaction as the selected data publication. The catalog selection owner
supplies exact projection changes. The installation publication owner supplies
the signed statement only after verifying the pre-state and exact candidate.
No model, provider callback, or sidecar client chooses a signer, an alternate
projection or a historical head. Stage and verify witnesses for genesis, both
ordinary publisher families, authorized control and authority effects, and the
new selected generation. A crash with a prepared intent uses ordinary exact
old/new/third recovery. An invalid or absent proof can keep the catalog tool
unavailable after authenticated recovery while the owner rebuilds it. A
staged generation never takes an old proof as current authorization.

Use a position-independent locator for authenticated proof nodes. Maintain
only the current witness tree in SQLite, with snapshot readers using SQLite's
read view. Update changed paths along with the authoritative row change.
Unreachable witness nodes must have an explicit pruning owner and cannot grow
with all past publications. Validate the exact signed predecessor and the
authenticated update paths before using any persisted proof as an upstream
source. When a predecessor cannot be proved, the write owner rebuilds from a
fully verified pre-state or leaves the catalog proof unavailable. A write
never blesses existing untrusted projection bytes by copying and signing them.
Scope changes remove the exact old three-field key and insert the exact new
one only for a typed selected row. Exercise selection, retirement, deletion,
scope move, and replacement of the minimum when multiple rows share a scope.
Verify an exact installed repair for older supported v8 roots with missing or
invalid lookup material.

Before retrieval, cap the canonical manifest preimage at 64 KiB and the
signed statement at 4 KiB. A witness node key may occupy at most 16 KiB.
Digest fields consume exactly 32 bytes each and the row count is a bounded
nonnegative SQLite integer. Cap one path at 128 nonempty nodes and each
operation at 65,536 fetched nodes and 16 MiB of proof fields, including the
envelopes. Check lengths and remaining budgets using SQL before retrieving
bytes. Charge those budgets independently of 4,096 candidate rows and 16 MiB
decoded input. Enforce any existing caller deadline across fence waits,
retries, suffix verification and response release. The native evidence
records catalog latency and concurrent outcomes separately from model time.

## Alternatives and current evidence

The active-mutable SQLite reader cannot borrow another process's verification
cookie. Retained sealed custody retires on active writes. The earlier pinned
WAL experiment kept full-store verification and exhausted attempts under
sustained publishing. Moving all operations through one verified publication
owner would preserve the preceding detection boundary at the expense of a new
deployment and authorization topology. The owner selected a scoped proof for
the existing multi-process deployment.

The [investigation](../v8-release-readiness/debug-catalog-cross-publication.plan.md)
binds the real failing path and installed reproduction. A read-only mapper
verified the existing 36-catalog manifest and the lack of a signed selected
scope index. The independent point experiment used current materialization
hashes and a separate SQLite witness reader. With 0/10,000/100,000 unrelated
keys, membership visited 2/35/44 proof nodes and opened one selected 55-byte
body. Absence visited 1/17/17 proof nodes and opened zero bodies. Eleven
rejection cases passed. The hypothetical scope root separately preserved
child-presence denial. The fixture anchor was provided by the experiment and
does not establish production signing, publication atomicity or writer cost.

- Probe `/private/tmp/memorii-catalog-point-evidence-probe.py`, SHA-256 `ec5d82b7196a4be11d5d7a7c5ce0aaf242308fded03fb1d5813860b6d0db3186`.
- Results `/private/tmp/memorii-catalog-point-evidence-result.jsonl`, SHA-256 `fc668e82c07b826f8e55590e41b03081028a28f56d060db7d5bf6dd936cafc1e`.
- Command `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii .venv/bin/python /private/tmp/memorii-catalog-point-evidence-probe.py`.

The write experiment matched a complete rebuild bit for bit across 36 synthetic
insert, update and deletion trials. It kept witness rows keyed by `(catalog,
key)` with a unique `(catalog, digest)` locator. Rotations and merges rewrote
changed paths. A separate pinned WAL reader authenticated its old root after
commit while a new reader saw the new root. The new view had no obsolete root
rows. At 100,000 unrelated keys, 20 changed records caused 201 to 762 witness
upserts and 2.8 to 14.4 ms of instrumented mutation and witness persistence
before commit. Rollback and net-zero update controls passed. Production
signing and complete publisher integration are separate evidence.

- Write probe `/private/tmp/memorii-catalog-witness-write-probe.py`, SHA-256 `5645065e052545e9b9921352843ae8407d86078cc89b0d6151348def024a3e17`.
- Write results `/private/tmp/memorii-catalog-witness-write-final-result.jsonl`, SHA-256 `c635efd83861821b8f62f3a9a244b0f8858dc11c4461046346bf378346227174`.
- Command `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii .venv/bin/python -u /private/tmp/memorii-catalog-witness-write-probe.py`.

The mapper found five current data publication roots. Runtime and memory
writes already expose the verified predecessor and candidate in their data
transaction. Genesis and legacy import build their initial selected image.
Restore, upgrade, and replacement share the staged named-generation builder.
Ordinary restore and commit recovery finalize an existing candidate without
rerunning the publisher. The witness therefore belongs in the exact data
transaction. Mode, backup reseal, enrollment and revocation can change
release eligibility while the data tuple stays fixed. Those controls keep
their current independent revalidation at each release.

A separate disposable registered ordinary writer experiment attached a
fixture-signed statement to a real candidate in the SQLite publication
transaction. A new service denied release in both pending windows. Exit before
SQLite commit aborted and retained the old witness. Exit after SQLite commit
finalized and verified the exact new manifest and 641-byte selected row
through a fresh service and SQLite handle. It exercised the existing public
recovery resolver without adding a production witness policy.

- Transaction probe `/private/tmp/memorii-catalog-transaction-cut-probe.py`, SHA-256 `b1e480b1f064b56ce44514d5a682ac5601121148da48388e804c6afa929fad6e`.
- Command from `memorii/`: `PYTHONPATH=. ../.venv/bin/python -W error -m pytest -q --tb=short -s -p no:cacheprovider /private/tmp/memorii-catalog-transaction-cut-probe.py`.

An independent targeted reviewer confirmed four contract requirements. This
packet adds the exact range and precedence rule, the authenticated incremental
predecessor, the scoped named/recovered release and cookie binding, and numeric
pre-fetch limits. Full review and actual multi-publisher execution remain open.

Transactional proof maintenance and recovery now have focused tests for
incremental writes, scope replacement, both signed intent cuts, import and
restore. The implementation plan records the current source and test evidence.
The cohort still needs to review the scope and evidence against every supported
root and the production bounds. Native write overhead, derived storage bytes,
and the complete installed workload remain release qualification work.

## Next action

Reconcile the independent review findings for the current proof contract and
its implemented release boundary.
