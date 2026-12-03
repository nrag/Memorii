# Managed replacement post-archive claim

- Work type: debugging
- Delivery fidelity: Level 3, first production rollout
- Status: complete
- Coordinator: Codex
- Baseline: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`
- Affected local candidate: `84e72c7d56bcfd77daa0e203e0c2ca8746a29c02`
- Parent: [Governed certification implementation](governed-live-certification-implementation.plan.md)

## Expected and observed behavior

The managed replacement test publishes a distinct governed claim after the
archived snapshot, then verifies that suppressing that absent-in-archive claim
remains enforceable during replacement. The candidate admits the later source
and reports `graph_transaction_authority_unavailable` before the fixture can
plan the suppression. The first failing assertion checks that the later graph
has a claim outside the archived inventory. The unchanged test passed on the
prior full Linux gate and failed both in the candidate's Linux suite and a
focused macOS run. The failing test and its exact storage selection remain in
force.

[Linux candidate log](/private/tmp/memorii-governed-v8-durable-84e72c7d.log)
[Focused macOS failure](/private/tmp/memorii-absent-managed-repro.log)
[Write-boundary probe](/private/tmp/memorii-absent-managed-diagnostic.log)

## Hypotheses and verification

| Cause | Discriminator | Status |
| --- | --- | --- |
| New directory identity/reservation rules alter a normal multi-fact transaction. | Trace the graph executor's exact noncommit reason and check the effect of an unbound legacy source. | Disproved. The retained reduction reload returns before graph identity or reservation runs. |
| The later write's publication, lease or protected snapshot rejects authority before planning. | Trace the first returned failure and compare a clean baseline with the exact same fixture. | The lease is valid and normalization reloads. The newly added reduction guard applies an execution-policy count of one to a two-operation retained bundle and rejects it before decoding. The clean baseline succeeds. |

The correction reuses the existing normalization recovery codec bounds for
the already verified retained bytes. The sealed execution policy still joins
across both authorities, and the typed reduction contract still requires the
exact operation identities from complete dependency groups. There is no
persisted format or authority policy change.

[Clean macOS baseline](/private/tmp/memorii-absent-managed-clean-base.log)
[Discriminating reduction trace](/private/tmp/memorii-absent-managed-reduction.log)
[Corrected managed replacement](/private/tmp/memorii-absent-managed-corrected.log)
[Corrected normalization reopen](/private/tmp/memorii-corrected-retained-normalization.log)
[Filesystem successor replay](/private/tmp/memorii-corrected-filesystem-successor.log)

The exact originally failing macOS selector passed after the correction in
193.63 seconds. The independently reviewed filesystem successor replay passed
all three cases. All three managed restore selectors, including the exact
earlier failure, passed inside the full Linux suite on frozen
`945b06ba61b17f8142b29296134ecc2520808dce`. The complete exact workflow
selection collected and passed all 107 cases under Python 3.11.18 on Linux
x64 with warnings fatal. The process exited zero in 2,855.81 seconds. The
test log SHA-256 is
`fe1f08d160eeaac5ee7892db51d84dfa8bf209d5b1e7d3648d7333abc13cd03a`.
[Corrected exact Linux gate](/private/tmp/memorii-governed-v8-durable-945b06ba.log)

## Closure

The independent correction review confirmed the existing bounded decoder,
typed group membership, and unchanged scope and recovery authority. Exact
candidate Ruff, Pyright and behavioral identity checks passed. This fix
preserves the existing storage format, so it requires no data migration.
The parent qualification plan owns any hosted checks on a live-ready revision.

`remaining_validated_p1_p2: []`
