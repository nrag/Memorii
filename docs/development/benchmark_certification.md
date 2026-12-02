# Benchmark certification

Live benchmark evidence is valid only for the exact clean commit that produced it. The
`Scheduled Benchmark Reports` workflow enforces this by checking out one full commit SHA,
verifying `git rev-parse HEAD`, requiring a clean source tree, and exporting the same value
as `MEMORII_SOURCE_REVISION` to every benchmark process.

The governed installation records the measured signed wheel SHA-256 alongside
the source revision and exact package tree digest. The aggregate compares that
evidence to the clean checkout and the release job's independent
`MEMORII_LIVE_WHEEL_SHA256` value. It verifies signed directory invocations
against `MEMORII_LIVE_DIRECTORY_ENROLLMENT_PUBLIC_KEY` and regenerates the
original policy inputs and directory declarations. Use the protected host for
governed replicates. The installed package constructs the governed sessions
using the machine deployment's activation material, scoped grants and fixture
enrollment. [Observation Activation Deployment](observation_activation_deployment.md)

The protected launcher derives the execution identity from the selected
production release, activation manifest, ownership and installed resources.
Both the launcher and aggregate require the independent
`MEMORII_LIVE_EXECUTION_IDENTITY_SHA256` pin. The manifest covers
`governed_execution_evidence.json`, which links every scenario's observed
`verified_semantic` writer to its native terminal and compiled-operation
receipts. The benchmark's `hybrid` setting continues to identify the policy
configuration. The aggregate requires a successful physical dispatch using
the selected structured-query model in each replicate.

## One-time workflow bootstrap

GitHub accepts `workflow_dispatch` only when that workflow path already exists on the
default branch. Before the first hardening PR can be certified, land a credential-free bootstrap PR
that adds `.github/workflows/benchmark-scheduled.yml` at the same path. The bootstrap must not
contain provider secrets, check out candidate code, or run benchmarks; its only purpose is to
register the workflow identity on the default branch. Keep that prerequisite PR isolated from
production, benchmark, prompt, and policy changes. Once it is merged, a dispatch using
`--ref <pr-branch>` runs the complete workflow definition from that branch. This setup is needed
only once; the complete workflow replaces the placeholder when the hardening PR merges.

For a merge candidate, dispatch the workflow on the PR branch itself, for example
`gh workflow run benchmark-scheduled.yml --ref <pr-branch>`. Manual dispatch always runs the live
matrix; it cannot be disabled by a repository variable. The workflow binds checkout, reports, and
the certificate to `github.sha`, so GitHub associates `Live Runtime Statistical Gate` with the
same commit being reviewed. This costly live check is a candidate acceptance gate, not a permanent
required check for every pull request. Configure `Unit Tests` and `Benchmark Contracts` as the
normal required checks for `main`. Before merging a designated candidate, require a successful
manual live run on its exact head SHA; if the branch advances, dispatch it again. Scheduled runs
certify the scheduled default-branch revision only when `MEMORII_RUN_LIVE_GATES` is `true`.

The matrix jobs upload source-bound reports. The aggregation job rejects mixed revisions,
dirty or unversioned source states, insufficient seeds or replicates, provider/fallback
rates above policy, weak confidence bounds, and inadequate simulated interval coverage.
It then validates `live_runtime_gate_summary.json` as `LiveGateSummary` and requires both
the gate summary and its coverage certificate to name the requested commit. The immutable
`LiveCertificationPolicy` is the only owner of workflow dimensions and gate settings. The
workflow derives its 40-seed by two-replicate matrix from that policy, runs a 2,500-trial
offline design audit before provider work, and binds the policy digest, input report digests,
source revision, and source-tree digest into the final coverage certificate. The interval uses
the conservative maximum declared within-seed correlation of 0.30 while the audit spans every
declared model and correlation point from 0.00 through 0.30.

Provider telemetry is orthogonal: provider-call status, extraction status, fallback outcome,
and final extraction source are recorded separately. A schema-valid empty response is a
successful provider call and an extraction abstention. A recovered fallback remains visible as
a fallback and does not turn the primary provider attempt into a second terminal runtime failure.

Governed certification reports bind two manifest members for provider accounting.
`governed_provider_evidence.json` records each physical model dispatch and the
terminal or query invocation it belongs to. `governed_runtime_receipts.json`
records the source and operation fences and the executed or skipped checkpoint
reads observed by the runner. An ordered dispatch inventory digest joins the
files, so removing a failed retry changes the evidence even when the request
digest repeats. Aggregation validates the exact observed extraction model
against the protected deployment's `launch.json` model and verified provider
release pin via the verified execution identity. It pins the separate structured-query model from
`MEMORII_LLM_MODEL`. A
replicate needs an observed successful dispatch for that query model. The
belief read dispatches only the authored query under its egress grant. The
validated model response permits or denies the protected rank request. The
protected reader owns identity, scope, evidence and citations.

`governed_execution_evidence.json` binds the measured production activation
and policy to the `verified_semantic` writer and independently reloaded native
terminals in every scenario. Aggregation checks this against the independently
pinned `MEMORII_LIVE_EXECUTION_IDENTITY_SHA256`. It also joins each score and
checkpoint to the regenerated original fixture before computing statistics.

Every fixture, evaluation, and system fingerprint uses the same content digest of the complete
installable `memorii` package tree. Files are ordered by canonical package-relative path and
hashed as raw bytes with length-prefixed framing. Generated bytecode and `__pycache__` directories
are excluded; missing or empty package roots, unreadable or non-regular files, and symlinks fail
closed. This conservative ownership boundary intentionally invalidates all benchmark certificates
after any installable package change, including code reached through dynamic imports.

Pull-request-triggered gates remain deterministic and credential-free. They run unit, static, packaging, prompt,
and benchmark artifact-contract checks against `${{ github.sha }}`. Simulator and runtime
fake-oracle runs are semantic gates. The runtime control uses production retrieval defaults
and requires every deterministic checkpoint to pass; a complete artifact containing semantic
failures is not acceptance evidence. Runtime provider quality is enforced separately by the
revision-bound live statistical gate. Live certification is an explicit pre-merge check launched
against the committed PR SHA because a statistically meaningful run is costly and requires
provider credentials; it must never execute unreviewed pull-request code with secrets or be
inferred from a developer's dirty working tree. Each live matrix job has a three-hour operational
ceiling so provider latency cannot censor an otherwise valid replicate near its normal runtime;
timeouts still fail closed as missing certification evidence.
