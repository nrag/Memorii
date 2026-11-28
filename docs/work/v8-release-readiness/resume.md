# v8 release delivery resume

Active work covers the [installed operator](milestones/installed-operator.plan.md),
[distribution](milestones/supported-distribution.plan.md),
[managed recovery](milestones/managed-recovery.plan.md) and
[bounded runtime](milestones/bounded-runtime.plan.md).
Baseline identities and ordering are in the [implementation plan](implementation.plan.md).

The ontology plans and observation-ledger release preparation changed through
a separate concurrent workstream. Leave those files, prior audit drafts and
VirtualEmployee work outside this operation.

Independent specification, correctness and test reviews are reconciled in the
implementation plan. The owner made both scope decisions on 2026-11-27.
Runtime checkpoint `2a9e140b` is on the same remote branch. Its committed
wheel passed installed operator and migration proof. Pi 1.7.0 and OpenClaw
2026.11.10 both passed the application-level journeys on that wheel.
OpenClaw's dedicated context engine passed persisted-history and revoked
provider-request checks. The owner approved Docker for validation only and
distribution of the wheel and pinned host archives. The isolated `ac10d5a1`
candidate verified both archives with one common wheel and the installed
operator. Installed replacement recovery now has verified read-only
maintenance, including pre-publication abort and post-publication forward
recovery on `19fa0924`. The later recovery checkpoints seal command
revocation, retain source-release denials and hand off a fresh exact native
credential on a sealed replacement. Installed proof on `898b202c` covers
read-only rotation, source-release revocation and retained provider
authority. Live replacement serving, complete authority composition and
release signing remain open.
The [qualification milestone](milestones/release-qualification.plan.md)
records both fresh-v8 workloads on each native platform for the same
`f2b1e25a` wheel and the owner's acceptance of the 47.36 ms Linux overage.
That wheel predates later installable branch changes.

Evidence maturity starts at specified for new behavior. Docker can prove
functional behavior. Native capacity and exact-candidate certification need
their own evidence.
