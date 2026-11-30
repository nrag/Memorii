# v8 PR cohort checkpoint

- Work type: PR review
- Delivery fidelity: Level 3, first production rollout
- Coordinator: Codex
- Date: 2026-11-30
- Status: changes required
- Related work: [previous cohort](pr-review.plan.md), [release qualification](milestones/release-qualification.plan.md), [catalog implementation](../catalog-publication-proof/implementation.plan.md), and [managed Hermes launch](../managed-hermes-launch/design.plan.md)

## Revision and review scope

The approval unit is [nrag/Memorii PR #126](https://github.com/nrag/Memorii/pull/126).
GitHub and the local remote-tracking ref agree on head
`facc83c4f62f2ad5ba6a2e47918b52f40c938dbc` on
`codex/durable-delivery-implementation`. The base and merge base are
`885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d` on `main`. The head tree is
`e735d48555773bed0da4ccb1c7d6038430aa88ec`, and GitHub reported provisional
merge `21e74bec7aa3795d2aa78b1e01b8bf1e2f5e559c`. The PR is a draft and GitHub
reported structural mergeability with protection still blocking merge.

The full patch contains 771 changed paths, including governed runtime and
storage, native and Hermes integrations, versioned decoders and release
artifacts, documentation, and workflow changes. The latest commit changed 51
files. The three reviewers surveyed the full path inventory by family and
traced installed entrypoints, the newest changes, earlier cohort findings,
and acceptance evidence. This checkpoint establishes a negative approval
decision. Full changed-line and authority-chain reconciliation remains before
a positive decision. The separately scoped post-v8 MessageStore documents
in commit `166bf525` need a release-scope disposition.

The complete inventory and patch were read from the frozen Git pair. Their
SHA-256 digests are respectively
`fb4a47d0fb676df1e2d4ae33274e63720a948ca9f2e8e40c142403975e67c79a` and
`e579bdf8f0fe6b5e0261f586d0bf0d1790fd3c19648aa2d42914df0c1f58949a`.
Reproduce them with `git diff --name-status --no-renames BASE...HEAD` and
`git diff --binary BASE...HEAD` using the revision IDs in this packet.

## Cohort disposition

| Product priority | Approval disposition | Finding type | Coordinator disposition |
| --- | --- | --- | --- |
| P2 | changes_required | Installed host integration | Confirmed by all three roles. An owner following the stock Hermes launch path cannot open a custody-registered root. The installed factory falls back to generic startup, which rejects registered custody. The test-only configuration call can select recovery. The stock pre-compression callback drains completed work without handing off the admitted task checkpoint. This breaks the required enrollment and restart workflow for an advertised host. [Recovery wiring](../../../memorii/memorii/integrations/hermes_recovery.py#L55), [registered startup guard](../../../memorii/memorii/core/persistence/factory.py#L470), and [checkpoint callback](../../../memorii/memorii/integrations/hermes_memory_provider.py#L547). |
| P2 | changes_required | Recovery operability | Confirmed by the correctness reviewer and coordinator. The installed managed drain can accept custody media but cannot load the historical replay configuration required for a sealed semantic replacement. Acquisition rejects before opening the spool. This blocks the documented operator drain for interrupted signed resumes on that supported recovery root. Primary-registered drain is a separate verified path. [Drain startup](../../../memorii/memorii/tools/runtime_consume.py#L260) and [sealed replay binding](../../../memorii/memorii/core/storage_administration/live_recovery.py#L196). |
| Not applicable | changes_required | Verification and release governance | Current protected check aggregates are incomplete. Concurrent native workload, exact-candidate live and recovery evidence, and post-signing clean-consumer verification still require their applicable current candidate. The local storage grid advanced its publisher between measurements and supplies installed functional evidence. |

No P1 was confirmed in the inspected paths. Current code and focused evidence
address the earlier registered-primary native serving and backup blockers,
historical receipt issuance, and custody headroom. The earlier drain finding
is only partially resolved because the semantic replacement path still
rejects. The catalog remediation re-review supplied evidence within that lane.

## Verification and hosted state

- The coordinator ran 85 focused warning-error tests successfully on the exact
  clean detached head using local Python 3.12. Coverage includes scoped reads,
  ordinary publication, raw upgrade, authority recovery, migration, generation
  selection, accumulator and import invariants, and stock timestamp framing.
  The test track separately passed 143 focused tests from an archived exact
  source copy. These runs provide local evidence with no full workflow parity
  claim.
- The test reviewer revalidated all 2,121 committed package-input pins and
  matched all 2,011 source and resource payloads of the local wheel
  `45e8a023781c6efeb1328f79ddc00c6504f670be4900ffe4d7fd807b5bfbe95b`
  to the current Git tree. The wheel has 33 focused installed checks and stock
  CLI callback evidence. The hosted Hermes container still installs editable
  source and runs a JSONL journey. The installed registered recovery fixture
  injects configuration from Python. Each proof keeps its own scope.
- The `main` protection API requires up-to-date `Unit Tests` and
  `Benchmark Contracts`. The [current PR Gates run](https://github.com/nrag/Memorii/actions/runs/46478510844)
  is registered as `pull_request` for the current head. At review time the
  protected aggregates had no reported results for approval. The provisional
  merge SHA is recorded separately from the run's head SHA. An executed
  synthetic merge ref was not attested by the completed check evidence.
- The only reported inline thread is resolved and outdated. The reported
  review is a bot comment without approval.
- Changed workflow identities for `pr-gates`, `reference-capacity`,
  `benchmark-scheduled`, and `canonical-evidence-parity-scheduled` are
  respectively `0d9650d7efb1fc84af48647fa0455c98347b2e51911e3994430ac33bcb7c9954`,
  `75fba44b66fc26f68b4429f1aa0c4c1f3ebaf5ab18c3a5b7ce1afcb13aa60f7d`,
  `4c75f54c724de1228d08320d44c09cef5a16cf7a5d6eca9dd78fb487bcdb5612`, and
  `5c6cce94568cd436fb83b05780d5464e2768c8bfcc0403898485bed8d010b2e4`.

**Decision** `changes_required`. The cohort does not clear the current head for
merge or progression to signing.

## Next action

Route the two confirmed installed-path findings into implementation and review
their correction at a new exact head.
