# Observation Activation Deployment Bootstrap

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
