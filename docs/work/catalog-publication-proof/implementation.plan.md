# Scoped catalog implementation

- Work ID: catalog-publication-proof-implementation
- Work type: implementation
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Created: 2026-11-30
- Last updated: 2026-11-30
- Parent WorkPlan: [bounded catalog publication verification](design.plan.md)
- Related WorkPlans: [catalog verification investigation](../v8-release-readiness/debug-catalog-cross-publication.plan.md), [v8 release delivery](../v8-release-readiness/implementation.plan.md)
- Baseline: `ec0b0aeba297975bf5662b12197d296cbdee8b46`

## Objective and completion

Ship a scoped, authentic current view for v8 catalog browse and relation
inspection, including independently advanced and recovered publications. Keep
startup, exact recall, explicit verification, and recovery on their complete
acquisition path. The parent design requirements CP-01 through CP-05 apply.
Completion requires a frozen candidate, verified installed entry points at the
required unrelated-history grid, negative release controls, and independent
review of the complete change.

## Progress and evidence

- The raw v8 materialization accumulator supplies authenticated membership,
  absence and ordered scope minima. Same-transaction publishers write bounded
  proof headers and incremental witness rows. Exact pending-intent recovery
  selects the same old or new data and witness atomically.
- Genesis, legacy import, and the shared named upgrade, older restore and
  replacement builder seed the exact selected image. Exact-current relocation
  preserves the attested snapshot. A verified pre-proof v8 image can be
  upgraded via the current reviewed `upgrade-runtime --raw-payloads` path.
- The managed reader authenticates both roots, selected record bytes and scope
  absence on the exact SQLite view. It verifies the connection's cookie before
  entering and after exiting the SQLite snapshot while the partition and
  publication fences stay held. A scoped read does not populate the full
  materialization cache.
- Recovered Hermes routes the two metadata tools through the same custody,
  registry, publication and data view. The owner checks the signed provider
  inventory against the observed sealed inventory and retains the full read
  and custody checks for other protected operations.
- A 36-test warning-error selection passed on the working tree for physical
  proof, current release, scoped and full corruption detection, registered
  intent cuts, recovery authority and activation selection. Another focused
  publisher and seeding selection passed 45 tests. Scoped Pyright reported
  zero errors, warnings or information for the new reader and active Hermes
  binding. A preexisting migration typing error was reproduced on the exact
  baseline. Neither selection is pinned installed release evidence.
- Independent review reproduced an oversized unrelated record blocking a
  normal point proof and identified witness repair, typed scope, Tier A,
  deadline, and exact-diagnosis gaps. The next revision added fixed-width
  point keys, staged proof repair, typed selected scope validation, durable
  Tier A quarantine after an out-of-band data commit, bounded contention
  handling, and full acquisition for managed exact diagnosis.
- Installed intermediate wheel `0b014769990413ba10061fcfc6e7a817c3ff42352c3e61dc1d5bbacd495c2cf6`
  passed the stock-provider catalog fixture with its Hermes ABI stand-in.
  After independent publications with 8 and 128 unrelated rows, browse
  and inspection each authenticated four selected bodies with 5,945 bytes
  and opened zero unrelated bodies. The respective single-call observations
  were 28.0 ms and 27.2 ms on local macOS. The raw output is in
  `/private/tmp/memorii-v8-catalog-installed.K7xNLlS4/catalog-probe.log`.
- The recovered Hermes fixture tested the public historical receipt and
  replacement commands, a separate writer advancing the sealed active root,
  browse and inspection without a full verification body open, and a new
  completed turn followed by restart. The scratch run passed in 111.50 s
  before the assertions moved into the existing CI journey. The exact stock
  Hermes process remains a separate gate.
- Installed wheel `d897e8e86c396dfbe348d29b93bbf7f6d5b4e2d3aa8a6203a86f77476f158b2a`
  passed 24 focused checks, including the recovered Hermes fixture, retained
  profile validation, current scoped release, and v8 proof repair. The local
  installed storage owner ran 20 warmups and 100 measured point reads at each
  unrelated history size. At 0, 10,000 and 100,000 unrelated rows, first reads
  took 1.247, 2.752 and 4.488 ms, and warm p95 took 1.554, 2.501 and 3.165 ms.
  Every request read the same four selected bodies with 3,528 decoded bytes
  and zero unrelated body opens. This is a local storage test with a separate
  publisher before each advanced head, so the complete concurrent native
  tool timing matrix remains open. Logs are in
  `/private/tmp/memorii-v8-catalog-verified.QE89LK3x`.
- The later wheel `de5dd392e20a3c20c882a25f47cca98d01179b7717c8f846022f150ddb9b09f4`
  passed 25 installed checks after the control deadline and digest-locator
  repair changes. The checkout passed 77 focused checks with warnings as
  errors and scoped Pyright was clean. The independent remediation reviewer
  reproduced and confirmed fixes for long unrelated identifiers, locator-only
  repair, and the previously blocking control lock. The installed log is
  `/private/tmp/memorii-v8-catalog-final.rQroUvlu/installed-focused.log`.
- The final local timestamp-fix wheel passed all 33 selected installed
  catalog, recovery and Hermes ABI checks. Its evidence is in
  `/private/tmp/memorii-v8-catalog-final.rQroUvlu/installed-release-slice.log`.

## Open verification

Independent review of the remediated proof contract and implementation remains
open. The complete installed workload grid, native host timing with concurrent
writers, and revision-bound hosted gates remain separate. The follow-up still
needs a clean candidate freeze.

## Next action

Reconcile the independent remediation review and bind the installed catalog
evidence to a clean release candidate.
