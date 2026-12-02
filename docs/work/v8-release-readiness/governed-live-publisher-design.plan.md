# Complete the governed live certification publisher

- Work ID: governed-live-publisher-design
- Work type: design
- Delivery fidelity: Level 3, first production release
- Status: active
- Created: 2026-12-01
- Coordinator: Codex
- Parent design: [Governed live certification](governed-live-certification-design.plan.md)
- Related implementation: [Governed runtime and qualification](governed-live-certification-implementation.plan.md)
- Reviewed runtime baseline: `2aedda05eb68d21f3506113664a7c46a0de50f1b`

## Merge and release sequence

Before merge, exercise the repository-owned publisher through the protected
launcher with controlled inputs, pass the complete local Linux suite, and
complete PR review and required GitHub gates. After merge, use one exact
`main` revision for the approved archive, installed checkpoint, and 80 live
reports. The release machine supplies live session authority for all ten
benchmark families and issues fixture grants. Release signing follows a
passing live certificate.

## Publisher implementation and required evidence

| Boundary | Current state | Required behavior |
| --- | --- | --- |
| Publisher entrypoint and archive | The checked-in host composes the installed publisher with the pinned production configuration. The packer validates and assembles prepared release material. | Obtain the archive, wheel, execution identity and enrollment key pins from the assembled production deployment. |
| Scenario normalization | The installed publisher creates a separate builder and recorder for each store. A controlled two-store test showed independent normalization and authority. | Preserve the exact model and release pin, verified authority, and per-scenario egress during a complete assembled replicate. |
| Scenario grants | The release-side issuer validates lower permissions and seals the visible inputs and scenario grant with the configured machine signer. The installed publisher verifies the signed grant before writer startup. | Issue the complete production grant inventory for directory, ownership, action, graph, query and continuation. Keep judge expectations outside publisher inputs. |
| Writer and read authority | The installed publisher starts the verified writer and opens native scoped reads. A controlled installed directory checkpoint returned the exact citation and unverified contradiction. | Exercise the complete assembled set of checkpoints and reconcile measured provider attempts. |

The existing deployment authorization publisher can issue signed deployment
authorization from fixed protected configuration. Reuse that issuer and the
activation target verifier. Use preissued directory invocation receipts where
possible so the runtime environment only needs the fixture verification key.
The directory invocation issuer and ownership source enrollment have separate
roles. Current production trust and lifecycle, the exact Luna model release
proof, and release issuance credentials must come from the configured
production authority.

The release machine supplies `issue_scenario_grant` with `issued_at` from its
trusted UTC clock immediately before the call. Fixture data supplies the
observation and query timestamps only. The installed consumer independently
rechecks the resulting grant window with its current clock.

## Store and fixture boundaries

Keep the one verified production authority required by `run-replicate`.
Its host capability selects a fresh normalization builder for each scenario
memory plane. The publisher prepares the scenario authorization and
normalization settings before it opens that plane. A builder is usable
only with its own atomic store. Each recorder collects only that store's
dispatches. The ordinary single-store capability keeps its current builder
path. A missing scenario binding or a mismatched model policy must fail
before the first provider dispatch.

Construct scoped and graph read authorities over the same activated plane
and writer. Use the registered graph observation session and current grant
provider. The read request must still match the scenario, exact scope set,
authorized query or action, and current grant. The graph observer must use
the resolved signed target and registry from the same writer. Exercise
initialization, reopen and partial startup failure in the first publisher
checkpoint. Keep production activation on the existing signed writer path.

Publish visible scenario inputs separately from the unchanged corpus and
fixture declarations. Index them by seed, replicate, scenario and partition.
Verify declared source positions, original text digests and invocation
receipts before constructing provider access. Use the original visible
checkpoint queries as the only query inputs and verify each exact query's
egress grant. Expected results, scoring labels and latent graph data do not
cross this boundary.

## Feasibility evidence

On frozen `11a0ba07`, a Luna dynamic authority bound the first canonical
atomic store and rejected the second with `Bootstrap V3 dynamic authority
store is substituted`. Independent dynamic authorities from the same model
release policy bound the two stores and retained distinct quote authorities.
This confirms that a fresh builder can preserve the existing store guard.
The current host capability implementation builds distinct normalization
bundles for two planes from one verified test production authority. The
archive packer round-trips through the launcher tests. The protected writer
cutover, mounted grant inventory and live graph observer still need a
combined installed two-store proof.
[Two-store probe](/private/tmp/memorii-publisher-two-store-normalization.log)
[97 boundary regressions](/private/tmp/memorii-live-publisher-boundaries.log)

## Verification

Prove an archive can be built, verified and staged without credentials. Then
build a controlled fully assembled launch that opens multiple isolated stores
under the same verified authority. Exercise one seed across all ten families
with the unchanged judges. Deny stale, missing and cross-scenario grants before
their read or dispatch, and reconcile SDK outcomes against the independently
reloaded receipts. The paid gate uses the real signed deployment after that
controlled proof.

## Next action

Bind the machine publisher to the configured production issuer and trust
roots, then validate the full installed replicate. The configured issuer
location and provider-backed immutable Luna release remain unverified. See
the [publisher implementation milestone](milestones/governed-live-machine-publisher.plan.md)
for bounded installed and focused test evidence.
