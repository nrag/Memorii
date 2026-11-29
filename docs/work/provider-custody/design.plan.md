# Provider custody and older replacement recovery

Work type is design. Delivery fidelity is Level 3. The baseline is
`4e12a302` and includes the committed learned ontology changes. The related implementation packet is
[managed recovery](../v8-release-readiness/milestones/managed-recovery.plan.md).
The governing release contract is
[recovery authority and cutover](../../design/v8_release_readiness.md#recovery-authority-and-cutover).

## Requirements and boundaries

| Requirement | Authority owner and required evidence |
| --- | --- |
| Restore current local catalog consent | The catalog policy owner validates the exact scope, row and generation. Current independent custody authenticates its encrypted payload and private generation staging includes it before signing. |
| Prove selected catalog | The installed package verifier validates the base pointer, immutable selected version, package closure and historical pins. The local catalog verifier independently binds its scope and lineage. |
| Recover writer authority | The semantic writer owner proves exact writer epoch, activation artifact, ledger head, graph replay, policy and registered codecs at the selected watermark. Any successor writer requires an explicit recovery migration. |
| Publish semantic suppression | The governance owner supplies the signed suppression closure and exact policy. The semantic writer commits a typed governance receipt with graph, reference, projection, checkpoint and ledger effects in one custody-backed publication. |
| Activate the provider | The managed provider root proves fresh authority and complete recovery before creating host context, opening the reader, or releasing provider data. A pre-existing provider cannot overlap the initial custody cut. |

## Evidence and design decisions

- Existing custody captures opaque row digests. It proves identity and
  structured terminal denials but cannot reconstruct newer local catalog
  values. Standing local policy is partition- and scope-bound and has a
  monotone generation. Reapply the authenticated canonical row in private
  staging. The signed member binds the physical repository. A logical
  policy namespace can differ, as in first-party Hermes. Preserve that
  namespace exactly and prove it independently before serving. The member
  is omitted for unsupported mixed-owner profiles or catalog releases.
  Managed-host consent needs its separate enrollment verifier.
- The catalog release owner publishes an immutable child and its selection
  pointer in one CAS and verifies the installed package. The writer owner
  binds its admission to the observation activation digest and complete
  ledger head. These closures cannot be reconstructed from the standing
  policy or row digests.
- An older data archive determines the selected graph and runtime watermark.
  Preserve that watermark unless the operator explicitly selects another
  verified data point. An exact compatible writer can be verified against
  that graph. A different current writer needs a signed recovery successor
  establishing a new authority epoch and proving the retained writer and
  selected graph together. Reuse the existing generation and manifest owners.
- Historical semantic checkpoints use a separate symmetric signing authority
  under the partition's protected key owner. Replacement currently copies
  neither the key nor an independently verifiable semantic checkpoint receipt.
  Minting a fresh key cannot authenticate the archived lifecycle or checkpoint.
  A recovery design must verify the exact historical prefix without putting
  prior signing authority in the replacement's serving registry. Full graph
  replay also leaves checkpoint provenance unproved. The durable storage
  design requires the original semantic verification rules during recovery.
- The observation-ledger contract disables legacy mutation recognizers after
  activation. The current ledger admits source and inference-group records.
  It has no governance-revocation receipt binding the selected graph event,
  replay and eligibility, reference updates, replacement projection records
  and pointers, checkpoint, and renewed ledger head. Adding a revocation index
  row alone cannot establish that closure.
- Apply retained denial policy from the independent seal before release.
  Suppression must handle a reviewed target absent at the chosen data point
  without inventing graph records. It needs a typed absence or historical
  reference proof before treating semantic enforcement as complete.

## Validation

Exercise a real older archive with a later local policy generation, wrong
scope and incompatible current policy. Confirm the installed signer commits
the restored rows and reopening verifies the exact selected generation.
Confirm an existing provider excludes initial registration until it closes
and rejected startup leaves host context untouched.

The remaining writer and governance tests need an activated provider graph,
restored checkpoint verification, source and graph references with distinct
revoked and unaffected results, exact replay and cache invalidation, both
sides of SQLite commit, and process interruption before and after custody
seal. Retain native and legacy behavior through these tests.

## Status and next action

The standing local policy and packaged selection restore through the
managed replacement owner. The provider lifetime and Hermes startup guards
keep registration and host identity initialization ordered. An older
archive with an activated graph preserves its exact replay authority record
and reconstructs the graph, but verifying the checkpoint still requires the
original verifier. The replacement read refuses before creating a key.
The projection-backed governance fixture still refuses the legacy write
without changing its publication or projection authority.

Next action is to design a verifier-only historical checkpoint receipt and
an explicit writer successor at the archive-selected graph watermark. The
receipt must bind repository, archive publication, lifecycle and historical
key identity, checkpoint and complete tail, and the reconstructed graph,
projection, and ledger coordinates. The successor must reference that
receipt, the latest independently retained writer, and the fresh lifecycle
and writer epoch. Archives with missing historical proof remain eligible
for existing maintenance paths. Provider activation remains gated.
