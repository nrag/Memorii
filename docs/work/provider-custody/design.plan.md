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

## Proposed integrated recovery contract

This section records the candidate design for review. The release design
and registered observation formats remain authoritative until the design is
approved with its compatibility and release evidence.

| Durable boundary | Proposal and rejection rule |
| --- | --- |
| Historical verification | An offline owner opens the exact staged backup under the existing signed archive checks, then replays the semantic graph, reference history, active projections and observation prefix against the archived registry and original checkpoint verifier. Validate every embedded native checkpoint as well as the aggregate checkpoint. The historical HMAC key stays with its owner. An independently enrolled receipt signer authenticates repository, installation, archive manifest, publication, generation and materialization digests, historical activation/admission and head, lifecycle and key identity, schema and registry history, ordered checkpoint inventory and replay results. A verifier selected by the archive or a replacement-signed assertion of prior verification is rejected. |
| Current writer witness | Independent custody retains the exact current canonical admission record and its verified inventory coordinate. Its publication belongs to the same repository and chain. The value is separate from the restored archive writer and carries no secret. A missing member leaves maintenance available. A pending writer or an unsupported policy profile gives no serving authorization. |
| Successor and continuity | The installed replacement owner binds the historical receipt and selected archived head to the latest independent seal and typed writer witness. The fresh serving epoch is above both retained epochs. Maintain effective restrictions, including evidence-only demotion. Reconcile or hold prior pending writes. Bind an independently trusted new checkpoint key and lifecycle to the exact archived barrier and the new active writer. Old activation, old checkpoints and old ledger entries remain immutable under historical verifiers. Detached receipt membership may authenticate only the exact historical checkpoint bytes it verified. New commits require the currently selected authority. An epoch, digest or receipt outside the boundary refuses activation. |
| Activated suppression | Publish an additive, versioned governance entry with an immutable result locator and receipt. Preserve the existing group and source encodings and package their historical decoders with their original commitments. Select a signed successor observation target with a continuity anchor over the exact prior activation and head. The governance entry consumes the next sequence in the same authoritative ordering. Its receipt commits the reviewed suppression and closure, graph event and exact reference, projection and checkpoint effects. A proved absence at the restored watermark records a scoped proof and consumes a sequence without inventing graph state. Missing evidence is unavailable. Entry and result digests are formed in one direction so each can be checked without a cycle. |
| Custody and release | Stage the canonical graph, reference, projection, checkpoint, writer and ledger changes with matching revision and record preconditions. The independent pending transition commits the reviewed candidate before local effect. Publish once, validate exact installed replay and reconcile or seal before opening a provider. Bind startup, intake and protected Hermes callback release to the same current seal and fresh scope. Pi and OpenClaw retain their separately verified socket release path. |

The current typed-value decoder selects one exact publication and admits
only the source and group arms. Adding a root changes the activation
fingerprints. A replacement cannot append a governance record to that
unchanged activation. An independent governance head would also change the
product's ordering contract. The proposal therefore preserves one ordering
and requires a compatible signed successor with frozen historical readers.

Proposed trust rule is to require receipt-issuer enrollment with the
independent custody owner before issuance, scoped to the installation,
repository and verification purpose. At restore, a current verified seal
must still authorize that verifier and its enrollment revision must cover
the receipt. Revocation or compromise requires an independently authorized
new proof before activation. In the ledger, the successor starts a new
registered segment at the exact verified prior head and next sequence.
The authenticated segment boundary chooses one exact decoder history and
checkpoint authority for each entry. Historical bytes are verified within
their old segment. Current append uses only the new segment and an exact
head precondition. A missing segment or overlapping prefix is unavailable.

Use a successor observation profile with a new binding version. Keep the
exact Profile 3 envelopes, registry commitments, decoder source bytes, and
historical wheel. Reuse source and group body schemas in the successor with
new envelope bindings. Adding a root to the old publication would change
the pinned decoder sources and activation fingerprint. In the successor,
sign the exact prior encoded head, global sequence, previous entry digest
and observation revision with the historical receipt, archive and current
custody coordinates. The successor activation commits that boundary. Its
first governance entry takes the next global sequence and binds the
immutable result digest. The result binds its locator and sequence without
including the digest of the entry that contains it.

A receipt with digests alone cannot serve historical materialization.
Retain the pinned historical verifier for exact reads, or authenticate a
bounded typed replay state and the exact membership of every checkpoint and
result the successor relies on. The active decoder must reconstruct an
authenticated historical result without relabeling it as a new observation.

The joint rehearsal uses the same installation and exact installed profile
with two archived native graph checkpoints and an archive older than the
latest authority. Issue the historical receipt offline, take the source
offline, restore, enforce one retained suppression and rotate credentials.
Prove retained recall, suppressed denial, fresh writes and restart after
activation. Verify absence of the historical key on the new host. Repeat
failure cuts on both sides of local commit and independent seal, and reject
substituted receipt, stale seal, wrong scope, changed historical checkpoint,
stale writer and missing registry or trust. An unpublished failure permits
abort. Published effects require forward reconciliation.

## Status and next action

The standing local policy and packaged selection restore through the
managed replacement owner. The provider lifetime and Hermes startup guards
keep registration and host identity initialization ordered. An older
archive with an activated graph preserves its exact replay authority record
and reconstructs the graph, but verifying the checkpoint still requires the
original verifier. The replacement read refuses before creating a key.
The installed archive probe decrypts and verifies an exact backup through
the backup owner. Using the historical key from its original owner, it
validates the full archived observation ledger and reconstructs the signed
semantic replay authority without changing the archived memory revisions or
copying a key into the staged archive. The projection-backed governance
fixture still refuses the legacy write without changing its publication or
projection authority.

The receipt implementation uses a distinct Ed25519 purpose and the issuer
enrolled in the current independent seal. The replacement plan binds its
exact digest. Staging joins it to the restored archive and writer, and the
signed activation marker retains it for reopening. The historical owner
can issue a version 2 receipt that binds every checkpoint digest and
original signature verified during replay. The replacement plan can require
a keyless replay of the exact decrypted archive before any local publish.
The verifier uses the enrolled issuer, archived target and registry history.
It consumes every signed member and compares the resulting graph, ledger
and full record inventory commitments. Its verification-only scope cannot
issue a checkpoint or install an active writer. The version 1 receipt
remains available for maintenance. The version 2 receipt supports one
checkpoint lifecycle and up to 1,024 exact signature inputs.

The operator APIs issue the receipt and configure the pinned replay target.
The replacement CLI accepts receipt media for the existing maintenance
route. The semantic replacement APIs also take independently verified
historical deployment material and the signed Profile 4 manifest. The
reviewed plan pins a separate deployment key and the exact suppression ID
in the custody bundle. The Profile 4 governance entry begins a new segment
of the existing sequence. The entry, result, head, graph effects, checkpoint
lifecycle and successor admission share one private CAS. The activation
journal covers its proof, and the independently sealed successor carries
the new writer witness. The signer slot is distinct from the archived key.

The successor reader uses retained SQLite row versions to reconstruct the
Profile 3 prefix and preserves its original bytes. Later native source and
group entries use a typed Profile 4 envelope with the original body schemas.
The recovered scoped reader holds custody and a freshly issued scope during
release from the exact sealed read-only publication. Its composition exposes
only that scoped read. Active serving still needs an ordinary-publication
owner for Profile 4 mutations on registered roots and exact protected
release composition in the normal harnesses.

Next action is to qualify the installed successor and guarded read against
exact recovery artifacts, including replay past the first governance entry.
