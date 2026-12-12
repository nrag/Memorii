# Vineyard reconstruction implementation

- Work ID: vineyard-reconstruction
- Work type: implementation
- Delivery fidelity: 1 (direct class only, controlled and native local proofs)
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [reviewed design](design.plan.md)
- Related WorkPlans: [prior branch baseline](../vineyard-graph-construction/implementation.plan.md)
- Canonical inputs: recovery base 2577e8248271b558e3bcf4067ca84f72cc8d568b and design SHA-256 8bd8b3298e368d22dcde9675cfd751fc2e24d7f78049e3c819e42d8fc5379a07
- Expected outputs: reusable direct-class extraction, independent evaluation of 52 previously ungraded rows, exact opening/branch comparison, and the private live command

## Objective, scope and completion

The 25-delivery Vineyard prefix must run through the real read-only class with
native Stanza, fork the two unchanged incident branches, and expose observed
extraction, evidence and graph improvements against the 52-row baseline.
No Harborlight, deployed/harness path, product storage, shared prompt,
new provider calls, GitHub workflows, or release gating is in scope.
The authorized no-network control must use the same extractor and consumer.
Real Luna is a user-invoked comparison. Keep original gold and source bytes
unchanged and mark any unresolved in-scope requirement explicitly.

## Canonical design and entrypoint

The reviewed design SHA and unchanged row contract SHA
7107f10f3b506b258d1a68b0af171b55196ee212f3cebd4d50c16035c70e5a9a
bind the operation. No deviations approved. [Entrypoint preflight](entrypoint-map.md)
maps complete existing callsites and zero deployed constructors by design.
| Root and callsite | Authority and observable proof |
| --- | --- |
| run_belief_world_evals._vineyard_report -> _Execution._session -> producer.make_session | Exact existing source envelopes and opt-in scoped BusinessEvidenceProfile. Config/native manifest digests recorded from the sessions that ran. Controlled SDK can use the pinned native analyzer for local proofs. No new host grants, no deployed callers. |
| BeliefAwareEntityExtractor.extract_source and verify_source_evidence | Authorize the original receipt, capture only bounded prebinding anchor offsets, bind closed EN/ES statement roles under the profile, and re-derive typed business statements on the consumer path. Report unavailable or incomplete trace honestly. |
| _with_independent_source_facts -> qualify_business_record -> source_proof_is_current -> replay._Consumer.prepare | Seven explicitly keyed record shapes across the six families require existing scoped source-policy and enrolled actor/issuer authority. No inferred canonical key from text labels. Revalidate exact roles, endpoints, eligibility and snapshot on the normal consumer path. Existing incident admission remains in charge. |
| _Execution.fork -> score_reconstruction | Both siblings fork the exact retained graph. The runner opens original reference and independently authored supplemental rows after both complete. Exact typed active/history/branch expectations and source/withhold proof independently drive the new gate. |

## Requirements and verification matrix

| Design requirement | Path and direct evidence needed | Current |
| --- | --- | --- |
| RECON-1 | Trace records separate observed stages and explicitly unavailable raw proposals by exact member/source binding. | verified locally |
| RECON-2 | Real Luna-first transport and native fallback path with generic source-local recognition and exact role witnesses. | verified locally |
| RECON-3 | Same-scope source and independently supported eligibility, scoped resolution, fail-closed attempted promotion and proof-positive contrasts. | verified locally |
| RECON-4 | Independent typed comparators for the 52 original rows, exact effect gate, and separate strict/partial/evidence/derived outcomes. | verified locally |
| RECON-5 | Native 25 + 2 replay against saved baseline, prior 20 evidence and branch checks, accept exact newly eligible effects only, two unknown floors. | verified locally |
| RECON-6 | No world input in runtime, renamed controls, isolated grader, review the new structured names with existing identity scanner. | verified locally |

Verification from the writable staged checkout and then the exact recovery
checkout uses the main repo Python 3.12 environment and pinned native Stanza
assets. Run focused source/replay/scorer tests, the static lint/types and
identity checks applicable to changed files, controlled direct eval, and native
fallback eval. Compare each of 52 old row keys strictly against the frozen
gold and baseline. Inspect the exact governed output with a targeted review.
No deployed gate applies at Level 1, no CI enforcement is claimed.

## Changed surfaces and identity

Work is staged in a shared temporary clone of recovery base. Original recovery
has four untracked design docs only. The main checkout is unrelated and
untouched. Intended changes are read-only source qualification contracts,
direct runner profile and scorer wiring, a supplemental eval-only expected
artifact, focused tests, and this plan. No public API, durable state schema,
new workflow/command, prompt, migrations, or registry changes. Behavioral
names are derived from business statement, reconstruction scoring and
effect/provenance contracts. Planning identifiers occur only in this ledger.

Authority chain: unchanged corpora and host actor/source inputs -> authorized
source receipts -> selected proof and evidence forms -> exact replay
consumer -> separately loaded typed comparator and report. Existing decoder
and incident result remain compatible. Roll back via the previous run
configuration and code, with no persistent writes.

## Execution, evidence and review log

- Mapper preflight reused from approved design because the selected root
  and existing authority boundaries have not yet changed. It is refreshed
  after wiring.
- Source writer (Terra class) owns core typed source recognition and its
  focused contract tests. Scorer writer (Terra class) owns the independent
  new evaluator, supplemental fixture and scorer tests. Coordinator writes
  the separate runner/identity wiring and this ledger. No overlapping files.
- Baseline real fallback replay at the exact original base exited 0 using
  the project Python and pinned assets. Artifact
  /private/tmp/memorii-vineyard-replay/stanza-reconstruction-preflight.json.
  Baseline evidence is observed for existing behavior only.

## Exact candidate and verification

The exact changed-code identity in both accepted reports is
b98949b8ded425c48fd525788e21df6f4f264c7dcc97e346516baef8d48df4ff.
The independent comparator supplement is
46a08850279192660304f6f881b269657acfc1761425abbea2faa3773b58e303.
The original source/history, reference, scope, signed branch, roster and
deployed component/prompt/schema fingerprints were checked unchanged.

- Native fallback report /private/tmp/memorii-vineyard-replay/stanza-reconstruction.json,
  SHA-256 1de6b2e6142848b9942c4a25323b48cdfa8f48a4e9fd68b1c0404126b12790ec.
  Controlled SDK plus real local analyzer report
  /private/tmp/memorii-vineyard-replay/reconstruction-verification/controlled.json,
  SHA-256 f8ae7bf10ada111485a3fe8765d01fcd0755e92b0ad65d83582f0b022ae8e5b1.
- Both ran 27 direct stages, kept the original opening and both branch
  graphs, passed both reconstruction and incident gates, and matched all 49
  new typed statement checks and 20 existing incident evidence checks.
  Native route recorded 129 prebinding role anchors over the opening,
  81 mock transport attempts and zero live ones.
- Of the 52 previously unscored rows, 33 have complete cited evidence and
  19 have partial evidence. All 52 strict misses have a specific diagnosed
  authority or source prerequisite. Strict opening coverage stayed 21/89.
  No incorrect committed effects. The finance control has its positive
  floor, while the footprint control correctly reports three absent keyed
  premises. Authorized synthetic replay proves the available and withheld
  footprint paths.
- Python 3.12.16 warning-as-error targeted suite passed all 392 tests
  with the pinned bilingual assets and no skips. Working directory stage
  root; run python -W error -m pytest -q -p no:cacheprovider on
  test_business_source_evidence, test_reconstruction_scoring,
  test_vineyard_reconstruction_entrypoint, test_belief_world_replay,
  test_attested_equipment_records, test_source_statement_evidence,
  test_organization_counts_runtime, test_booking_revision_replay,
  test_conversation_qualification, test_incident_scoring under
  evals/source_extraction, and memorii/tests/unit/tools/test_identity_hygiene.py.
  The selected tests include actual native EN/ES assets and adverse evidence
  controls. Ruff 0.17.6, targeted Pyright 1.1.414, the canonical identity
  scan, and git diff --check passed. No workflow or released package change.
- Native command used the existing run_belief_world_evals_native.sh with
  --world vineyard --language en --backend fallback --model gpt-6-luna,
  config /private/tmp/memorii-vineyard-replay/english-stanza.json, and assets
  /private/tmp/memorii-eval-open-assets-verified with local Python 3.12.
  The controlled SDK used the same config and assets with --backend controlled.
- Known preflight failures were a controlled analyzer without assets
  withholding its staffing proofs, and a temporary Ruff import-order finding.
  Both have explicit acceptance: a negative test proving the missing-assets
  control fails closed, and the final configured control and static checks pass.

### Focused independent review

Initial reviewer matched the frozen source/graph results and identified
only a Level 1 verification required change (product priority Not applicable).
The old footprint test directly supplied booleans. Remediation as a bounded
evidence action added declarative control row bindings and an actual
positive two-site plus keyed region replay, with omissions of the second site
or region. The same scorer marks each deficient replay incomplete. The
finance control also exercises real missing staffing proofs at the direct
entrypoint. The reviewer rechecked both and confirmed closure with no new
approval blockers. No production authority or gold changed.

`remaining_validated_p1_p2: []`

## Next action

The user can run the separate live Luna comparison on the reviewed bytes.
Live model quality and deployed integrations have no verification claim.

## Outcome

Level 1 implementation locally verified. The original incident contract
and frozen fixture graph are preserved. All implementation/test/fixture
files are prepared for the recovery checkout with a byte verification
manifest. Provider qualification and other worlds are outside this operation.
