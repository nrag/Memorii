# Post-v8 PostgreSQL MessageStore Implementation

- Work ID: post-v8-postgresql-message-store
- Work type: implementation
- Delivery fidelity: Level 2 early real-world testing
- Status: blocked
- Coordinator: Memorii implementation coordinator
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: [MessageStore Formal Approval Remediation](../virtualemployee-integration-approval/design.plan.md)
- Related WorkPlans: archived `docs/work/virtualemployee-integration-approval/postgresql-connection-debug.plan.md`
- Canonical inputs: [Approved PostgreSQL MessageStore design](../../design/postgresql_message_store.md), [Level 2 approval record](../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md), frozen revision `107234e90745341d77718e01aacf4dfa2c39462b`
- Expected outputs: a repository-owned installed acceptance gate and a reviewed post-v8 integration revision ready for a Memorii pull request
- Start condition: the staged SQLite v8 changes have merged into the intended Memorii integration branch

## Objective

Make the approved PostgreSQL MessageStore capability ready to land alongside
SQLite on the post-v8 Memorii line. Carry forward the existing implementation
and reproduce its full installed acceptance suite from a clean checkout.
A consumer can select either registered backend explicitly. The PostgreSQL
configuration starts a fresh signed v2 history.

## Completion Contract

- A clean implementation checkout builds and installs its own wheel. The
  test runner and proof inputs resolve entirely from that checkout, with
  documented test dependencies and native PostgreSQL 15.20 binaries.
- One unfiltered invocation passes all nine existing cases, or the same
  assertions under an explicitly reviewed equivalent collection. Capture
  the exact target base, head, tree, wheel digest, Python and database
  versions, command, case results and exit status.
- The integration delta preserves the registered factory, SQLite behavior,
  native claim and trust boundaries, signed v2 bytes and restore outcomes.
  Applicable package, static, integration and required branch checks pass
  on the final revision. Confirm CI-only results separately where applicable.
- Independent review covers the integration delta and any changed production
  authority paths. Record `remaining_validated_p1_p2: []` and link the exact
  test evidence before handing off the branch for a PR.

## Scope

| Included | Excluded or deferred |
| --- | --- |
| Reuse the approved package implementation, make its installed gate portable, and integrate on the post-v8 Memorii line. | VirtualEmployee deployment, ScyllaDB migration, staged SQLite v8 edits, legacy PostgreSQL conversions, Daybreak and cloud scans. |
| Document backend selection, fresh v2 provisioning, and the normal authority and restore boundaries for a Level 2 consumer. | Deployed host or gateway qualification, production WAL and backups, physical erasure qualification, rollout and release sign-off. Those belong to separate work. |

## Constraints And Invariants

- Keep the reviewed candidate and wheel immutable as evidence. Any code or
  fixture change happens in a separate isolated post-v8 checkout. Preserve
  unrelated changes in the main workspace.
- Use the registered `memorii.message_store` factory and explicit backend
  configuration. Keep PostgreSQL data and current control physically
  independent, with runtime row security and current grant checks in place.
- Preserve exact source spans, gateway receipts, signed publication
  membership and materialization roots, current-body checks, and fail-closed
  retry and recovery. Preserve SQLite's own format and lifecycle.
- Use synthetic messages and a controlled gateway for deterministic
  verification. Use disposable PostgreSQL servers. Keep review identifiers
  in traceability documents and out of runtime identities.

## Sources Of Truth And Design Baseline

Apply repository precedence from `AGENTS.md`. Read the Memorii spec, storage
details, event model and implementation rules before the adopted PostgreSQL
design. The approved design resides at `docs/design/postgresql_message_store.md`
in `107234e90745341d77718e01aacf4dfa2c39462b`. The linked formal approval and
reference and replay proposal supply traceability. The adopted design governs
where the proposal includes broader behavior. This plan introduces no
semantic changes or approved deviations.

The tracked acceptance collector is
`memorii/tests/message_store_acceptance/run_installed.py` in that revision.
[Static tooling](../../development/static_tooling.md) and the integration
target's workflow files define applicable deterministic checks.

## Current State

The candidate already implements the approved package behavior. Its wheel
`cb20c8c65f272656dfc977a93441b30c69f2f5e8ca048ec2e9bb0a3a439dde30` passed
all nine installed cases in 414.701 seconds on Python 3.12.16, PostgreSQL
15.20, and SQLite 3.54.1. Independent verification and byte checks identified
the same installed package. This is revision-bound local evidence.

The passing run required caller-supplied, content-pinned proof inputs, an
offline wheel cache and driver wheel, and a temporary adapter for native
PostgreSQL. A developer starting from only the frozen Git tree cannot use
that proof path directly. Earlier Docker and relay timeouts remain diagnostic
evidence. See the [full installed results](../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md#combined-gate-closure).

The isolated source branch is `codex/message-store-metadata-replay` and the
reviewed tree is `266b98c70602e479f67fc475618964b065d9a8cb`. The integration
target has not been pinned in this WorkPlan. The feature comparison base
`898b202c6228f132f039927a039395592075c7b7` exposes an 18-path seed. A direct
comparison with the observed `origin/main` at `885c7db7` exposes 447 paths,
including staged SQLite v8 work. The current, dirty design workspace and
staged v8 are outside the integration checkout.

## Assumptions And Open Questions

- **Verified.** The approved runtime changes and frozen signed vectors exist
  in the candidate. The recorded unfiltered native run passed.
- **Working assumption.** Retain the same assertions and use a thin,
  repository-owned native PostgreSQL test fixture. Prefer reusing proof
  helpers and existing dependency locks over reconstructing equivalent tests.
- **Open.** Identify the existing post-v8 target from the release handoff and
  check its storage owner prerequisites before integrating. Record how the
  dedicated installed gate will be run on the PR head. The observed workflow
  does not enforce this MessageStore gate.
- **External decision.** A real deployment host, gateway, and production
  operating model belong to a later qualification WorkPlan. None is needed
  to build and verify this package on the frozen lineage.

## Requirement Coverage Ledger

| Requirement | Implementation | Tests | Other evidence | Status for this WorkPlan |
| --- | --- | --- | --- | --- |
| Explicit SQLite and PostgreSQL selection and independent current control | Reuse the registered factory, backend configs and canonical owners. | Installed SQLite effect recovery and PostgreSQL namespace, authorization and restore cases. | Locally verified on `107234e9`. | implemented |
| Transcript availability, effect recovery, DREV-432/433/435 | Reuse installed transcript, lexical, notice and recovery paths. | Restore authority, interrupted effects, overlap and real lexical lock. | Locally verified on `107234e9`. | implemented |
| Complete native claims and protected support, DREV-436 | Reuse bound authority, source spans, gateway receipts and support reduction. | Native claims, abstention, audience, origin deduplication and withdrawal. | Locally verified on `107234e9`. | implemented |
| Signed v2 publication and restore, DREV-437/438 | Reuse typed registry, signed publisher and replay owner. | Three registry cases, generic host proof, exact head and authenticated tail recovery. | Locally verified on `107234e9`. | implemented |
| Repository-owned installed verification | Put reusable proof inputs, dependencies and native database lifecycle under the test owner. | Clean-checkout build and complete installed run. | Temporary native environment confirmed feasible. | not started |
| Post-v8 integration and handoff | Apply and reconcile the approved implementation on the selected base. | Full installed gate, affected branch checks and revision-bound review. | Target comparison still pending. | not started |

## Milestones

| Milestone | Observable outcome | Depends on | Status |
| --- | --- | --- | --- |
| [Repository-owned installed gate](milestones/installed-message-store-verification.plan.md) | A clean checkout builds and tests both installed backends with a tracked native PostgreSQL fixture and all approved assertions. | Verified SQLite v8 merge, pinned post-v8 base and frozen approved candidate. | proposed |
| [Post-v8 package integration](milestones/post-v8-package-integration.plan.md) | The selected post-v8 base accepts the approved package and the final revision passes the reconstructed gate and applicable checks. | Verified installed gate and identified post-v8 base. | proposed |

## Change Map And Identity Ledger

| Surface | Plan |
| --- | --- |
| Public API, storage, transactions, recovery and retrieval | Carry forward the approved `build_message_store` and `message_store*.py` authorities. Existing signed v2 purposes, record members, workspace namespace, control separation and SQLite format keep their reviewed identities. |
| Test support and package build | Retain the collector and case names. Locate native PostgreSQL support, proof fixtures and dependency inputs under existing test and packaging ownership. Name any new fixture for its behavior. Refresh only affected pins and evidence. |
| Documentation | Add the reproducible installed command, backend selection, supported runtime and Level 2 recipe for provisioning fresh PostgreSQL data and control. Keep `DREV-*` and plan identities in evidence and WorkPlans. |
| Prompts, model selection, external adapters, deployment, production CI policy | Outside scope. Preserve current contracts and existing required branch checks. |

## Migration, Rollout And Rollback

Use a fresh PostgreSQL v2 namespace in Level 2 environments. The package
does not acquire a v1 or draft-format migration path. SQLite continues with
its existing native storage. Preserve the previous package for rollback of
an unused disposable trial, and preserve each backend's data and current
control independently if the environment has accepted writes. An older
binary or a restored data image cannot provide authority for a newer v2
history. Deployed rollout, production data recovery and monitoring belong
to the later deployment qualification.

## Verification, Decisions And Reviews

- 2026-11-29. Recorded the implemented candidate as the baseline and a
  repository-owned installed suite as the first milestone. Production code
  and test code were unchanged during planning.
- 2026-11-29. Read-only code-mapper preflight checked the registered package
  root, runtime authority chain, comparison base and test ownership. The
  [integration packet](milestones/post-v8-package-integration.plan.md) records
  the exact source anchors and gates. The coordinator independently verified
  the 18-path and 447-path comparisons and the observed package entry point.
- 2026-11-29. The user authorized committing the plans and deferred both
  implementation milestones until the staged SQLite v8 changes merge.
- Keep the failed Docker published-port and relay runs in the evidence
  ledger. The direct native baseline limits their effect on this plan and
  leaves Docker repeatability unresolved. The [approval record](../../reviews/virtualemployee-integration/memorii-message-store-postgresql-approval-107234e9.md#combined-gate-closure)
  identifies the archived command and fixture digests.
- Reuse the frozen cohort's evidence for unchanged runtime paths. Challenge
  proof parity and any new or rebased authority paths independently. Use a
  separate linked PR-review WorkPlan when reviewing the eventual PR as an
  approval unit. If test architecture or CI gating needs substantial
  redesign, use a separate testing WorkPlan.

## Blockers And Limits

The SQLite v8 merge blocks all implementation, including the installed-gate
fixture work. After the merge, confirm the merge revision and pin the actual
post-v8 base. Docker-only execution is insufficient evidence from this
machine. Production qualification and broad platform matrices are deferred at
this delivery fidelity.

## Next Action

Resume after verifying the SQLite v8 merge. Record the merged revision and
pin the post-v8 implementation base before starting the
[installed gate milestone](milestones/installed-message-store-verification.plan.md).
