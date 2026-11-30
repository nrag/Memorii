# Installed Hermes historical replay

- Work ID: hermes-historical-replay
- Work type: implementation
- Delivery fidelity: Level 3, first production release
- Status: active
- Coordinator: Codex
- Created: 2026-11-30
- Last updated: 2026-11-30
- Parent WorkPlan: [managed Hermes launch design](design.plan.md)
- Related WorkPlans: [v8 release delivery](../v8-release-readiness/implementation.plan.md)
- Canonical inputs: [v8 recovery authority](../../design/v8_release_readiness.md#recovery-authority-and-cutover), [historical deployment](../../development/observation_activation_deployment.md#replacement-operator), [Hermes trial](../../design/hermes_conversation_memory_trial.md)
- Expected outputs: an installed recovery operator path for historical Hermes receipts and an independently sealed semantic replacement, with exact-byte and failure evidence

## Objective, design baseline and scope

On `ec0b0aeba297975bf5662b12197d296cbdee8b46`, an owner could supply verified
historical Hermes replay only as a preconstructed Python object. The release
coordinator authorized the determinate slice that reads the exact original
Hermes sidecar through installed commands and passes candidate decoder inputs
to the approved historical and independent custody owners. Use the primary
canonical home preserved by the existing recovery contract. No new persisted
record, signing purpose or development support profile is introduced. The
historical reader does not replace the fresh-primary bootstrap, ordinary
launcher, task enrollment, live scope or pinned actual-host callback gates.

## Completion contract and requirement coverage

| Requirement | Installed implementation | Evidence and status |
| --- | --- | --- |
| HML-02 | `memorii-operator backup issue-historical-receipt`, `replacement-plan`, `replacement-stage`, `replacement-seal` and `replacement-activate` accept `--historical-hermes-profile-file`. | Prove receipt and archived checkpoint authentication, scrubbed refusal of conflicting profile/source, sealed stage and same-home recovery using the console script without `OPENAI_API_KEY`. Checkout command proof in progress. |
| HML-01, HML-03, HML-04 | Outside this slice. | Fresh launch, live protected callback proof and exact Hermes host qualification remain in the parent. |

Completion requires the console recovery round trip and native parity,
static/architecture gates, exact-wheel packaging and focused independent
review. A post-recovery bridge fixture demonstrates the existing composition.
It supplies no stock launch or current-grant acceptance evidence.

## Production entrypoint bindings

| Trigger and composition root | Exact input and validation owners | Output or failure |
| --- | --- | --- |
| Installed `backup issue-historical-receipt` | Owner capability, private staged archive plan, independent custody and trust/key, participating issuer key directory, and mutually exclusive historical profile selector. `load_historical_hermes_replay` checks bounded owner-only original bytes, canonical home and issued profile. The existing receipt owner verifies archive attestation, issuer, exact writer/activation and checkpoint replay. | Existing signed portable receipt in owner-only file. Invalid replay writes no receipt. |
| Installed `backup replacement-plan` and `replacement-stage` | Private Hermes profile and signed historical receipt plus existing reviewed target/key and suppression. Plan constrains the exact receipt and target. Stage checks the authenticated archive/receipt and reconstructs replay before publication of the inert destination. | Reviewed plan, then exact inert root. Archive or decoder mismatch refuses publication. |
| Installed `backup replacement-seal` and `replacement-activate` | Same historical profile locator, independent media, exact signed replacement marker and receipt. Existing owners reverify independently retained authority and historical replay. | Sealed then read-only activation. Live local authorization remains separately required. |

## Changed surfaces, constraints and identities

- `hermes_local_authority.py` retains existing strict canonical JSON decoding
  and adds bounded owner-only historical candidate parsing. Existing live
  authorization still checks wall-clock expiry and live profile identity.
- `hermes_recovery.py` resolves the candidate for the exact canonical Hermes
  home. `current_bootstrap_v3_authority.py` reuses the native decoder-resolution
  owner with immutable historical time and no live capability construction.
- `runtime_operator.py` routes one mutually exclusive retained historical
  source for these existing operations. Credential, key, independent seal,
  signed plan and bundle formats stay under their current owners.
- The CLI flag and resolver names are behavioral identities. The source
  profile and signed receipts keep their existing versioned protocol
  identities. Planning IDs stay in this ledger. No new artifact format is
  introduced. Product source changes require a single refresh of the parent
  release's installed-source manifest and wheel pins after source freeze.
- Rollout retains private original profile bytes for the exact historical
  package. A package/profile mismatch refuses replay. A previous wheel that
  lacks this CLI reader can use only its previously supported recovery paths.

## Verification, progress and evidence

On 2026-11-30 the checkout parser and existing recovered Hermes test passed
after replacing the historical Python factory extraction with the retained
profile loader (`2 passed`, warning errors enabled). The parser test checks
expired historical input, canonical-home mismatch, symlink and oversize
refusal, and that the loader does not publish live authority. The console
rehearsal passes no API key and exercises valid historical material, a distinct
same-home activation, mutually exclusive source selection, and the signed
receipt/target path on unrelated processes.

Run from `memorii/`:

```bash
../.venv/bin/python -m pytest -W error -p no:cacheprovider -q \
  tests/unit/integrations/test_hermes_local_authority.py::test_retained_hermes_profile_resolves_only_historical_replay \
  tests/integration/test_hermes_bootstrap_v3_product.py::test_recovered_hermes_completed_turn_uses_the_sealed_writer \
  tests/integration/test_managed_replacement_restore.py
../.venv/bin/python -m ruff check memorii/integrations/hermes_local_authority.py memorii/integrations/hermes_recovery.py memorii/core/semantic_ingestion/current_bootstrap_v3_authority.py memorii/tools/runtime_operator.py tests/unit/integrations/test_hermes_local_authority.py tests/integration/test_hermes_bootstrap_v3_product.py
../.venv/bin/python -m pyright --pythonpath ../.venv/bin/python memorii/integrations/hermes_local_authority.py memorii/integrations/hermes_recovery.py memorii/core/semantic_ingestion/current_bootstrap_v3_authority.py memorii/tools/runtime_operator.py
```

Installed wheel `d897e8e86c396dfbe348d29b93bbf7f6d5b4e2d3aa8a6203a86f77476f158b2a`
passed the historical profile and signed replacement journey as part of a
24-test installed selection. The journey uses the installed operator for
historical receipt, replacement plan, staging, seal and activation. It then
verifies browse and inspection following an independent publication, commits a
completed turn under the sealed writer, reopens, and denies release after live
consent is withdrawn. The fixture explicitly loads the managed deployment in
the test process. The stock launcher, primary enrollment and native checkpoint
callback evidence remain with the parent design. The raw output is in
`/private/tmp/memorii-v8-catalog-verified.QE89LK3x/installed-focused.log`.
No independent implementation approval has been recorded.

The later wheel `de5dd392e20a3c20c882a25f47cca98d01179b7717c8f846022f150ddb9b09f4`
passed the same historical operator and recovered host fixture within a
25-test installed selection after catalog deadline and repair changes. The
raw result is in `/private/tmp/memorii-v8-catalog-final.rQroUvlu/installed-focused.log`.

Wheel `45e8a023781c6efeb1328f79ddc00c6504f670be4900ffe4d7fd807b5bfbe95b`
passed 33 installed checks after the stock persisted-timestamp fix. The
selection covers the historical receipt and replacement commands, retained
profile validation, normalized timestamps, and scoped release and repair.
The raw result is
`/private/tmp/memorii-v8-catalog-final.rQroUvlu/installed-release-slice.log`.

## Next action

Review the exact installed historical receipt and replacement evidence before
freezing the parent release candidate.
