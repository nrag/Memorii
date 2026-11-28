# Managed replacement-host recovery

State partial. Requirement REL-02.

## Installed continuation

Level 3 first production rollout. Resume on
`codex/durable-delivery-implementation` at `3370cdd4`, using the approved
[recovery design](../../../design/v8_release_readiness.md#recovery-authority-and-cutover)
and [authority mutation matrix](../validation.md#authority-mutations-and-durable-contracts).
Existing untracked work belongs to other operations. Keep the fresh v8 default.

| Required path | Existing owner | Verification |
| --- | --- | --- |
| Retain independently current authority | Recovery custody, control export, read-grant, mode and suppression owners | Registration and postbackup mutations through installed commands. Missing or inconsistent custody stops before protected effect. |
| Recover without the source host | Backup owner and staged replacement | Install a wheel in a fresh environment. Receiver has only archive, independent custody and separate key media. Renew authority explicitly and check old authority and suppressed records remain denied. |
| Failed cutover | Replacement quarantine, signed pending head and seal | Abort only before durable effect, or retry forward at the exact pending coordinate. Pending root denies ordinary access. Reopen with an actual prior installed package to check compatible rollback or offline refusal. |

The code mapper and test reviewer are read-only. The recovery writer owns
production and regression changes. The coordinator owns this packet, clean
installed evidence, candidate review and branch publication.

The first recovery-only probe wheel passed the installed rehearsal in two
separate network-disabled Linux containers. The source root existed only
on the first container's disposable tmpfs. The receiver mounted the
data archive, independent custody and key media without access to the old
root. After a process kill before the destination rename, an explicit
abort kept the exact prior authority seal and left no destination. A new
reviewed plan reached sealed, read-only v8. The prior installed wheel
refused activation. The restored grant rejected its pre-revocation epoch,
the old bearer was absent and the runtime query excluded the suppressed
record while returning a control record. This probe precedes candidate
freeze and final checks.

The installed slice is a stopped read-only maintenance workflow. Create the
data archive before registering maintenance custody. Keep the data archive,
the control custodian and separate decryption/signing media available. Run
`memorii-operator recovery register` with the stopped source and retain the
trust descriptor independently. Use the custody-aware commands
`recovery revoke-read-grant` and `recovery apply-forget` to seal postarchive
denials.

On the receiver, `backup replacement-plan` previews the archived watermark
and binds the retained authority, destination and prior-host fencing
evidence. Review its plan and digest, then use `replacement-stage`,
`replacement-seal` and `replacement-activate`. After a pre-publication
failure, `replacement-abort` verifies that the target remains absent and
re-seals the unchanged authority. After destination publication, resume the
exact staged generation through its seal. Never roll the independent head
back to the archive's security state. Activation opens the replacement
read-only. The custodian is a trusted separate failure domain selected by
the operator. The local container rehearsal demonstrates source isolation
and does not qualify physical custody redundancy.

The frozen `f7123a58` wheel reproduced that probe and reconciled forward
after a second process kill after the replacement rename. The independent
specification, correctness and test reviews found release-relevant gaps in
the owner fencing attestation, loss preview, unpublished staging copy
cleanup, activation retry readiness, and legacy backup and forget
acknowledgment under concurrent custody registration. These findings
require a remediation delta before the maintenance slice is approved.

Next action: verify the remediation delta and repeat the clean receiver
rehearsal on its committed wheel.

Use the [authority table](../validation.md#authority-mutations-and-durable-contracts)
and existing signed backup, restore and generation owners. Persist independent
pending and sealed authority, verify the archive history prefix and stage the
new root inert. Prove normal and older readers refuse before the independent
seal. Current suppression and holds survive. Require fresh issued authority.

Run older restore, backup fence, governance, installed loss-of-host,
interruptions, unavailable custody and rollback proof. Record exact caller
and evidence families before freezing the milestone.

## Local implementation evidence

Typed independent custody now verifies signed pending/complete authority,
checks exact predecessor and participant effects and refuses stale or
unsealed input. The control bundle format binds signed member inventory to
the anchor and reuses encrypted snapshot custody. This lower-level mechanism
supports a tested replacement from an older archive after moving the old root
away. The integration proof independently holds the latest signed state,
interrupts at pending publication, retries the exact transition, rejects
opening the inert root, retains suppressions and activates only after seal.
The focused recovery suite passed 18 tests. Managed backup manifests bind
the selected spool identity and high-water in the same snapshot barrier.

The maintenance composition now exports current signed control, finalized
tuple, suppression and terminal read-grant denial state under independent
custody. An unavailable custodian prevents the prepared read-grant
transition. The integration test interrupts after the epoch write and after
the audit write, then retries the exact operation and verifies one effect in
the sealed bundle. A replacement after loss of the live root preserves
actual postarchive suppression and grant denial. Reusable bearer material
and owner capability are absent from the bundle. The 56 focused recovery,
operator and backup tests passed.

The next maintenance slice registers an exact signed mode owner. It retains
pending custody before writing the local quarantined mode effect, seals the
exact successor, and releases the root only after local activation. Tests
interrupt both after local effect and after sealing, prove idempotent retry,
and verify that ordinary mode changes and held partition openers deny.
The 57-test focused suite passed. This slice requires the exact retained
publication and has an internal entrypoint. Ordinary data-head drift and
other production authority writers still need closed composition.

The maintenance forget owner retains independent pending authority before
its suppression write and seals the exact suppression and signed epoch
effect. The focused proof restarts after the file-only and local control
cuts, then reconciles one suppression and one journal effect. Legacy direct
forget and retention deny after custody selection. Nineteen related focused
tests passed. Active-mode custody composition and erasure remain open.

Full production replacement recovery still needs the complete authoritative
live deny-state writers and codecs, physical custody failure-domain
qualification, historical signer rotation, a bounded streaming journal
reader, and process cuts across every public opener and delivery worker.
The offline reader fails closed above its 16 MiB metadata bound. The
installed maintenance route cannot activate live serving.
