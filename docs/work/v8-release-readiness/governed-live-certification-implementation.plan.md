# Implement governed live certification

- Work ID: governed-live-certification-implementation
- Work type: implementation
- Delivery fidelity: Level 3, first production release
- Status: active
- Coordinator: Codex
- Created: 2026-12-01
- Parent WorkPlan: [Release implementation](implementation.plan.md)
- Governing design: [Governed live certification](governed-live-certification-design.plan.md)
- Related evidence: [Installed replicate diagnosis](debug-live-replicate.plan.md), [Configured directory enrollment diagnosis](debug-directory-model-enrollment.plan.md), [Directory implementation](governed-directory-admission.plan.md), [Checkpoint reads](governed-checkpoint-reads.plan.md), [Terminal lookup](governed-terminal-lookup.plan.md), [PR review](pr-review-governed-live.plan.md)
- Baseline: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c` plus the existing local delta. Preserve the owner's benchmark document at worktree blob `02682bc142a6342d589a5a622cb61e0d5394d2ba`.

## Completion

The measured installed entrypoint executes every family of the original
framework-neutral benchmark with current machine authority, canonical writes,
scoped results and independently counted SDK dispatches. Aggregation verifies
the versioned fixture, exact wheel, exact revision and original policy. The
complete local Linux Durable Storage job precedes push. The PR is reviewed
and merged after the required hosted gates pass. Build the wheel and prepare
the production deployment from the exact merged `main` revision. Run the
40-seed by two-replicate live certification on that revision before release
signing. The directory diagnostic and deterministic checks remain bounded
evidence during implementation.

## Milestones

| Milestone | Outcome and evidence | State |
| --- | --- | --- |
| [Shared governed evaluation](milestones/governed-certification-runtime.plan.md) | Real installed directory and belief checkpoints use shared scheduling, verified structure, separately retained reports and the unchanged judges. Extraction and structured-query SDK observations record physical dispatches. | Controlled installed checkpoint proofs passed. A complete original 25-observation scenario passed the shared runner and reconciled actual dispatches to independently reloaded terminal evidence. |
| Family-complete installed sessions | Task-scoped ownership, belief ranking, identity lineage and execution continuation through their native authorized owners, plus all original scenario controls. | All ten families passed representative controlled protected checkpoints using their original queries and judges. The exact wheel passed the directory checkpoint, guarded Hermes controls and 15 installed native tests, and the independent frozen delta review is closed. |
| Configurable extraction model | Protected launch config, verified ownership and egress, installed SDK, provider evidence and aggregation share the exact provider release. | Implemented. `2aedda05` passed the controlled installed Luna checkpoint, exact replay, three installed Hermes regressions, 135 focused tests, six signed diagnostic tests, all eight offline artifact build and validation jobs, and statistical preflight. Ruff and Pyright passed. |
| [Machine publisher](milestones/governed-live-machine-publisher.plan.md) | Issue signed scenario grants, verify the configured activation and model release, and open verified scenario stores through the protected launcher. | The checked-in launcher completed one controlled installed scenario. A focused installed source-trust checkpoint returned the exact directory citation and preserved the unverified report. Repository issuance and read-release freshness checks passed focused tests. |
| PR and production qualification | Pass local Linux before push. Complete PR review and hosted gates before merge. Publish the protected deployment and complete all 80 live runs on the exact merged `main` revision. | Hosted run `46800937056` concerns old head `2aedda05`. Linux on `6cc5c691` finished with 106 passes and one managed-recovery capture failure. The signed point-read fix passed focused authority tests and is under full local Linux verification. The benchmark runbook records the release owner's merge-first sequence. Production deployment is pending. |

## Next action

Confirm a complete passing local Linux run before updating draft PR #126.
The [PR gate recovery plan](pr-gate-recovery.plan.md) owns the current
Linux verification and the earlier hosted checks.

## Remaining release verification

The real deployment needs a published archive for the reviewed revision.
GitHub already has the
provider credential and the `gpt-5.4-nano` query setting. It lacks the deployment
run ID, archive, wheel and execution identity pins, and directory enrollment
public key. The publisher also needs provider-backed evidence of the exact
immutable Luna identifier before paid dispatch.

GitHub metadata on 2026-12-01 showed no matching deployment artifact, release
publisher workflow, or registered self-hosted runner. The repository workflow
downloads the deployment from its producing Actions run. The packer creates
the archive on the release machine from already prepared inputs.

The release owner confirmed this Mac is the release machine. The existing
Ed25519 preparation and signing interfaces support a dedicated qualification
key. A scratch verifier passed the installed composition check with a
controlled key and rejected a substituted signature or wheel, another trust
domain, an expired authorization, and a withdrawn lifecycle. Its production
trust inputs still need to be configured. The release-product signature is
after qualification.

A scratch uploader renders a one-commit GitHub workflow to fetch the exact
archive from a same-repository draft release asset, validate its digest, and
upload the expected Actions artifact for the merged revision. Local rendering
and invalid-input checks passed. The Mac retains signing keys. Live upload
permissions and the production archive remain to be exercised after merge.
On the tested `60d4304d` source, an ephemeral issuer generated and verified
1,000 public directory invocation receipts covering all 40 policy seeds.
The two replicates share original fixtures and need separate scenario grants.
OpenAI lists `gpt-6-luna` as the available Luna identifier. The public model
page alone does not establish an immutable provider release for qualification.
[OpenAI GPT-6 Luna model reference](https://developers.openai.com/api/docs/models/gpt-6-luna)

After the PR is merged, publish the deployment for the exact merged `main`
revision. Use that deployment for measured live verification and all 80
replicates. Release signing follows qualification.
[Exact Linux log](/private/tmp/memorii-governed-v8-durable-2aedda05.log)
[Publisher candidate Linux log](/private/tmp/memorii-governed-v8-durable-60ebb7c2-py311.log)
[Hosted PR Gates](https://github.com/nrag/Memorii/actions/runs/46800937056)
[Installed Luna proof](/private/tmp/memorii-directory-startup-0N2Djw/frozen-2aedda05/host/verified-installed-luna-directory.json)
