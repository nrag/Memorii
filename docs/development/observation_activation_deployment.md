# Observation Activation Deployment Bootstrap

## Installed Directory Checkpoint

Use `tools/directory_checkpoint_host.py` as the template for a protected
diagnostic host. Provision its `authority(configuration, receipt)` callable
in the host source before reviewing and pinning that source. The callable
returns the installed `DirectoryCheckpointRuntimeInputs` from operator-owned
authority. Keep issuer private keys in the external provisioner. Keep the
authority tree read-only and separate from the scratch store and mutable
release watermark.

Run `tools/observation_activation_launch.py` with the isolated interpreter and
protected bootstrap, deployment configuration, and provisioned host pins
described in the [preparation guide](observation_activation_preparation.md).
Append the installed command arguments after the launcher's module pins.

```text
-- prove-directory-checkpoint --storage-root /absolute/scratch --authority-root /absolute/authority
```

The host supplies the measured installation configuration and verification
receipt to provisioning, checks that the returned activation target carries
the same configuration and receipt, and matches the authority's wheel hash
to the measured Memorii distribution. The installed CLI receives the actual
command arguments and the protected runtime inputs within that process.

## Governed Live Replicates

`tools/live_certification_host.py` runs the installed publisher for
`run-replicate`. In the pinned `deployment_configuration.py`, define
`live_certification(configuration, receipt)` with lazy imports. The launcher
calls it after measuring the installation and enabling the import-origin
guard. Its `LiveCertificationPublisherConfiguration` supplies the production
bootstrap capability and verifier, directory enrollment, scenario grant
verification key, and a resolver for signed scenario inputs. The installed
publisher verifies that material and constructs `LiveCertificationRuntimeInputs`.
The selected model and provider release SHA-256 must be present in the verified
ownership authority. The machine publisher verifies that the provider advertises
the selected identifier as an immutable release, retains the evidence it checked,
and uses its SHA-256 in the release material. The exact identifier is used in
egress grants and SDK requests. The response must identify that same model.
The publisher verifies each scenario signature before opening storage. The
signature binds the measured execution identity, replicate and scenario,
visible observations and queries, grants and model release. The publisher
activates a verified writer for each isolated `ProviderMemoryService` and
uses the signed source, graph, scoped read, and query egress grants. The
installed package runs the evaluator and reloads native terminal evidence for
provider accounting.
The launcher compares the independently configured wheel hash with the measured
installed distribution before building authority. It also verifies the exact
clean Git revision against the installed package bytes and requires the signed
activation target to name the same wheel. The artifact manifest covers
`installation_source.json`.

The statistical job gets the release wheel SHA-256 and directory enrollment
public key from trusted release configuration. The publisher also pins
`MEMORII_LIVE_EXECUTION_IDENTITY_SHA256` to the verified signed activation and
installed production policy. The statistical job matches these pins to each
replicate and independently regenerates the policy corpus and complete fixture
declarations. The enrolled machine signs directory invocations. Fixture trust
scores stay with the evaluator.

The publisher derives `governed_execution_identity(authority, target).digest()`
with the exact installed candidate after verifying production authority and the
signed activation target. Configure that digest as
`MEMORII_LIVE_EXECUTION_IDENTITY_SHA256` for the protected run and statistical
gate. The installed reducer supplies the actual writer mode and linked
operation evidence after each scenario.

The scheduled job downloads `live-certification-deployment-<revision>` from
the same repository's Actions run named by `MEMORII_LIVE_DEPLOYMENT_RUN_ID`.
`MEMORII_LIVE_DEPLOYMENT_SHA256` independently pins its `deployment.tar`.
Prepare the offline installation and activation paths under
`/tmp/memorii-live-certification/<revision>`. The archive includes
`live_certification_workflow.py` and a root `launch.json` naming the
repository, Git revision, exact Python version, wheel hash, `extraction_model`,
`extraction_model_release_sha256` and SHA-256 pins for the protected launcher,
bootstrap, configuration and provisioned host. For v8 qualification, use the
publisher-verified GPT-6 Luna release identifier. A mutable provider alias
cannot authorize a call. Change models by publishing a new archive and issuing
matching authority, egress grants and execution identity. The installed wheel
can be reused.
The manifest schema identifier is `memorii-live-certification-deployment-v2`. Archive
members must use canonical relative paths and be regular files or directories.
The provider key is supplied only to the final protected launch step.

Use `tools/live_certification_workflow.py pack` to assemble the archive once
the protected host is provisioned. `--prepared-root` names the publishable
installation tree containing the four pinned host modules, `environment/`,
and `authority/`. Include signed public authority artifacts in that last
directory. Keep signing keys with the machine issuer. The packer computes the
module and archive SHA-256 pins, validates the completed archive, and writes a
new archive at the supplied `--archive` path.

The release machine supplies signed activation material and issues scenario
grants with `issue_scenario_grant` in
`memorii.core.benchmark.live_certification_grants`. The issuer verifies the
directory invocation, exact visible inputs and scenario ports, and current
source and provider egress authority before asking its enrolled signer for a
signature. Publish the returned grant and public authority material with the
archive. The protected runner verifies that data and checks current consent
at checkpoint release and across graph pages. Its live normalizer uses
`build_governed_live_normalization` and the installed SDK. Enroll the proposal
capability fingerprint derived from the same model-bound resource policy.
The directory diagnostic uses isolated scenario credentials and controlled
provider transport.

## Bootstrap Verification

`tools/observation_activation_bootstrap.py` is the trusted launcher-side
pre-import verifier for the Observation Activation target.  It is standard
library only and must be pinned independently by release/deployment tooling.
It intentionally does not import `memorii`, invoke an installer, parse JSON,
read environment configuration, or execute an installed entry-point.

The launcher constructs the protected frozen `DeploymentConfiguration` from
its release-prepared deployment record, starts CPython 3.11+ with a newly
created private `-X pycache_prefix`, and calls:

```python
facts = verify_deployment(
    configuration,
    private_pycache_prefix=launcher_created_private_prefix,
)
```

Only after this succeeds may the launcher import Memorii.  It then converts
the same protected configuration and returned `DeploymentVerificationFacts`
to core's typed `DeploymentConfiguration` and
`DeploymentVerificationReceipt`; it must not rebuild either from request data,
environment variables, a manifest, or an installed package.

The verifier requires exact interpreter implementation/version/platform,
unloaded Memorii modules, the configured `sys.pycache_prefix`, no Memorii
bytecode in the installation or private prefix, canonical non-overlapping
nofollow site and scripts anchors, and an installed closure matching the
configuration.  It validates every distribution's normalized metadata and
RECORD bytes, all RECORD-owned files' hashes and sizes, RECORD traversal only
to the two anchors, and all site entries.  Scripts may contain host-owned
launcher/interpreter files; every configured script must nevertheless be
RECORD-owned and pinned.  It rejects symlinks, special files, editable or zip
shadow selection, package bytecode, unrecorded site files, duplicate ownership,
and unsupported policy literals.

The configuration records only a release-prepared wheel digest; verification
does not claim to reconstruct or reinstall that wheel.  Release preparation
must verify wheel bytes before its offline `pip --no-deps --no-compile
--no-index --target` installation, build the complete row closure afterwards,
and launch a separate fresh verifier process.  Preparation/signing are owned
by the release tool and are deliberately outside this bootstrap module.

Before the first Memorii or selected-dependency import, the trusted host calls
`install_selected_distribution_origin_guard(configuration)` and retains the
returned guard through composition.  The guard is a normal meta-path finder:
it validates each selected `ModuleSpec` before its loader executes, including
transitive imports, native extensions, and namespace packages.  A namespace is
accepted only when every search location lies below its declared distribution
root.  The host may call `guard.remove()` only after it no longer needs this
deployment boundary enforced.  This is a deployment check in the trusted-host
TCB, not a defense against a process that has already modified Python's import
or filesystem observations.

## Replacement Operator

Run semantic replacement through this protected launcher. Supply the prior
deployment through `--retained-configuration` and
`--retained-configuration-sha256`. The launcher measures the complete
archived wheel installation without loading its code. The host receives
`retained_configuration` and `retained_facts` by keyword. Place operator
arguments after `--` to pass them to the host as `argv`.

The pinned host module converts the retained configuration and facts through
the bootstrap converters. It selects the independently signed historical
manifest and registry and resolves them with
`resolve_retained_observation_activation_target`. Pass the verified
target and registry as `HistoricalReplayConfiguration` to
`memorii.tools.runtime_operator.main(argv, historical_replay=...)`.
For planning and staging a semantic suppression, also supply a
`ReplacementSemanticConfiguration` with the release-approved signed
successor target, an independent deployment public key, and the selected
arbitration policy. The launcher selects these inputs from the reviewed
deployment record.

Run `backup replacement-plan` with `--historical-receipt-file` and
`--semantic-suppression-id`. The operator binds the exact target, trusted key
fingerprint, receipt and suppression to the reviewed plan digest.

For the installed native deployment, pass
`--historical-native-deployment-file`, `--semantic-target-file`, and
`--semantic-target-public-key-file` to both `replacement-plan` and
`replacement-stage`. Use the original signed native deployment and a
separately retained successor target public key. Pass the reviewed plan
and its digest to `replacement-stage`. The native operator selects the
installed project assertions policy and binds its evaluation time to the
retained suppression. Pass the same original signed deployment to
`replacement-seal`, `replacement-activate` and `serve`.

Use the same protected historical configuration for `replacement-stage`,
`replacement-seal`, `replacement-activate` and `serve`. After read-only
activation, use the ordinary recovery commands to enroll each fresh native
source and seal the change to active mode. Pass the independent custody
directory, trust file and control key to `serve`. Pi and OpenClaw use their
usual capture and recall callbacks against that operator. Their native
capture preserves source evidence under the selected writer and makes no
model call.

To resume an interrupted native delivery on a semantic replacement, run
`memorii-consume --managed --drain` with the same independent custody, current
owner capability, and private historical native deployment file used by the
operator. Select it with `--historical-native-deployment-file`. For a Hermes
semantic replacement with pending native deliveries, use
`--historical-hermes-profile-file` with the original retained authorization
instead. The drain authenticates the replacement and historical writer before
opening its spool. A registered primary uses the current custody inputs alone.

For an embedded Hermes host restoring semantic memory, pass the installation
root, independent recovery media, current owner capability and verified
historical replay configuration to
`HermesRecoveryDeployment`. The trusted host enters
`configure_hermes_recovery(deployment)` while starting the standard Hermes
provider. The provider opens the sealed active generation before binding local
identity. The running provider uses the ordinary completed-turn and model
configuration. Restart it when an operator advances custody. The existing
local Level 2 host authorization is still required. Keep operator-owned
copies of the Hermes installation identity, local Level 2 authorization and
local operator context outside the data root. Restore these private files
at the same logical Hermes home before starting the plugin. The SQLite
backup and independent control bundle govern Memorii storage authority.

Stock Hermes in v8 supports the local memory provider, including authorized
recall after restart. Managed task enrollment, managed launch of a registered
root, and checkpoint-backed task resume in stock Hermes are deferred. Do not
point stock Hermes at a registered managed root for task recovery. For an
installed managed task workflow, use Pi or OpenClaw with an owner-issued grant
for the exact task and native session.
