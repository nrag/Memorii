# Implement belief-aware entity extraction

- Work ID: read-only-entity-extractor
- Work type: implementation
- Delivery fidelity: 1, a fixture-backed direct Python class and offline evals
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Approved design WorkPlan](design.plan.md)
- Related WorkPlans: None
- Canonical inputs: [Approved design](../../design/entity_extraction_pipeline.md), design SHA-256 `998e8ea79890d16491c2a6a0d81a9b0964e4e89b4bd0ea22e00c90ec80570ef5`, and its governing documents
- Expected outputs: In-process read-only class, controlled bilingual seam and composed-path evals, and verified scope closure

## Objective and completion

Pass one authorized message to the direct class with one injected
read-only graph capability. Get exact source-bound entities and
relationships, independent beliefs and review or change proposals.
Implement and run the independent source, reader, and belief evals
before running the composed sequence in English and Spanish. Close only
after reviewing the implemented path and its observed outcomes.

## Baseline and scope

Worktree `/private/tmp/memorii-bilingual-source-extraction`, branch
`extraction_evals`, base `5397b2f49f72cfb5eec845d3c78bd3b5767834de`.
The worktree has pre-existing extraction, eval and design edits. The
primary checkout has the user's memory accumulation benchmark edit.
This operation owns only its own new code and assets listed below. It
uses the existing Luna candidate transport, Stanza fallback and binder.
The injected reader supplies scoped snapshot and evidence. No storage,
durable policy, schema migration, Hermes, live provider calls, public
API, prompts, sealed test corpus or workflow changes are in scope.
Remove the direct prototype caller and isolated module to roll back.

## Requirements and proof

| Design requirement | Independently reconstructed behavior | Strongest local demonstration |
| --- | --- | --- |
| EE-01 | Verify the exact authorized source before analysis and recheck current source-bound egress at dispatch. Reuse control, exact span binding, then independent semantic qualification. | Controlled Responses envelopes through the actual transport in EN/ES. Exact ranges, open labels, incorrect sign/direction, all/mixed invalid versus abstention, three confirmed failures and uncertain completion with attempt bounds and fallback accounting. |
| EE-02 | Resolve identity and confidence evidence with separately scoped keyed reads on a single snapshot. | Exercise distinct IDs/types, weak and new identities, local endpoints, incomplete and empty keys together, bad snapshot/access, and independently supported existence vs insufficient type. Inspect actual graph queries. |
| EE-03 | Assess the exact normalized proposition and time slot with new, prior and opposing eligible evidence. | Assert corroboration, independence, dispute, correction authority, negation and contextual inactive/attributed evidence. Exercise same slot with source-direction inversion, duplicate replay and an unchanged authorized sibling. |
| EE-04 | Infer only one typed derived relationship from three supported premises on the same occurrence. | Require exact premise citations; withhold on planned, unknown, disputed or mismatched premises. Inference outcome remains review-only. |
| EE-05 | Compile typed lists, dispositions, evidence and unresolved reasons, including date precision and comparable prior values. | EN/ES exact date from the actual adapter, targets and versions for correction and review for withdrawal, stale snapshot or duplicate rejection by a fixture consumer. |
| EE-06 | Localize failure with independent class evals and run the actual assembled path. | Four named eval selections. Each groups by EN/ES. Use fixed controlled raw responses, independent validation labels, and record exact result/attempt counts and execution evidence. |

The failure matrix in the approved design also applies. The most consequential
guards are source authorization before transport, graph scope/expiry and
per-key coverage, precise role binding, and independent evidence origins.
Test closed status discriminators with invalid inputs when data can cross the
reader boundary. Genuine numeric source labels and IDs remain accepted
as data.

## Changed surfaces, identity and bindings

| Surface | Owner and in-process binding | Effect and gate |
| --- | --- | --- |
| New `memorii.core.semantic_ingestion` prototype modules | `BeliefAwareEntityExtractor.extract` calls source runtime, local qualifier, authorized pinned reader, and assessor/compiler | In-memory return. Tests exercise entrypoint; no production route or persistent state. |
| Prototype seam and composed-path evals | Direct caller constructs extractor with controlled real transport, local analyzer and fixture reader | Scores fixed labeled notes and closed guard cases, with no runtime imports of eval data. |
| This WorkPlan and evidence | Coordinator records exact design and tested code scope | Documentation, no CI class changes. |
| Pre-existing user and prior feature work | Existing owners | Excluded from this implementation; preserve in place. |

Names for new Python, test and fixture identities must describe behavior.
Design requirement identifiers are traceability data and must not become
behavioral names or runtime literals. There is no generated or published
schema to update. Existing source transport contracts and host-owned
authority remain canonical. The reader only has query operations.

The preflight mapper traced the existing direct candidate transport, the
recovery controller's validated attempt states and the source binder.
Its read-only proof identified terminal outcome collapse inside
`StanzaOnlyRuntime`. The new direct class composes that runtime with a
per-message in-memory compare-and-set journal and observes the separately
authorized dispatch and analyzer boundaries.

### Production entrypoint bindings

| Requirement | Exact in-process binding and observed outcome |
| --- | --- |
| EE-01 | `BeliefAwareEntityExtractor.extract_source` binds `SourceMessage` to the existing request. The exact source permit is checked before each dispatched simulated SDK request. The runtime owns the three-failure policy. Typed diagnostics preserve reject/abstain/indeterminate and fallback distinctions. |
| EE-02 | `BeliefAwareEntityExtractor.resolve` supplies the caller's read-only capability and one verified scope/snapshot to keyed identity and proposition reads. The declared comparison-slot orientation can validate prior inverse relationships while inconsistent scope, date or role coverage withholds dependent changes. |
| EE-03–05 | `BeliefAwareEntityExtractor.assess` reads the resolved stage, checks scope/expiry, projects evidence and returns exact dispositions. Separate proposition versions identify evidence-attachment and correction targets. The bounded work-history inference is review-only. |
| EE-06 | `test_belief_aware_extractor.py` invokes each public stage with controlled inputs, then calls `extract` with the assembled transport, local analyzer and graph. This is the shipped in-process prototype surface. There is no production deployment or Hermes caller in the Level 1 scope. |

## Progress, review and evidence

- 2026-12-06. Verified the approved design checksum and separated prior
  extraction and documentation edits. One writer implemented five
  isolated component modules. The coordinator authored independent
  validation notes, host fixtures, and the four direct-class eval groups.
- 2026-12-06. The early test matrix review identified paired proof required
  for expired and incomplete reads, independent entity/type evidence,
  egress revocation between attempts, and contextual versus competing
  origin, time and lifecycle. The evals include those pairs.
- 2026-12-06. Direct source and reader checks passed. The two initial
  assessment failures reproduced in both languages. The writer fixed
  independence by attested origin rather than occurrence and prevented a
  factual attachment to a hypothetical prior. The re-run passed, then
  the composed path passed.
- 2026-12-06. The independent reviewer reproduced three material issues
  in both languages. The writer corrected all three in one batch. The
  targeted independent re-review and 124 direct evals verified the delta.

| Confirmed review finding | Disposition and proof |
| --- | --- |
| A prior slot's declared value could contradict its actual endpoints. | P2 changes required, data integrity. Validate anchor/value positions against the declared predicate and slot orientation. Two malformed shapes downgrade coverage. Both languages accept the valid inverse orientation. |
| Evidence attachment omitted its unique versioned target when alternative rows were included as context. | P2 changes required, proposal handoff. A proposed attachment explicitly names one eligible version while retaining comparison context. The reviewer separately confirmed two eligible equivalents withhold attachment. |
| Source-exact calendar evidence could appear to verify an unrelated model-proposed type. | P2 changes required, belief evidence. Assess the literal independently from the open proposed type. A `machine` label stays insufficient while the calendar date stays qualified. |

### Final local verification

Validated exact installed Python sources with
`evals/source_extraction/verify_installed_source.py`. Used the
`memorii-extraction-stanza-only:local` Linux container with networking
disabled, Python 3.12.16, and an offline package install with
`--no-index --no-build-isolation --no-deps`. Provider SDK responses and
local analyzer output were controlled. The fixture authorizes test-scoped
reads and uses in-memory state. The sequence invoked
`pytest -q -W error -p no:cacheprovider -o pythonpath=` on
`evals/source_extraction/test_belief_aware_extractor.py` once per
`-k source_stage`, `-k reader_stage`, `-k belief_stage`, and
`-k prototype_path`, in that order. JUnit counters by case ID checked
both language counts and zero failures/skips. Command exited 0.

| Stage | English | Spanish |
| --- | ---: | ---: |
| Source grounding, qualification, transport and fallback | 21/21 | 21/21 |
| Scoped reader and separate identity/type/existence assessments | 16/16 | 16/16 |
| Belief, proposal dispositions, and bounded inference | 19/19 | 19/19 |
| Full direct-class prototype path | 6/6 | 6/6 |
| Total | 62/62 | 62/62 |

The same installed run passed 41 existing Stanza candidate, runtime and
Luna transport tests. Changed-file Ruff and Pyright passed using Ruff
0.17.6 and Pyright 1.1.414. The repository behavioral identity check
also passed. Repository-wide Ruff with that local version reported
48 findings, all on pre-existing files, with the same file/rule counts
when retested from an archived clean copy of base `5397b2f4`.
No CI or release workflow is part of this Level 1 proof. Live model
quality, a production graph adapter, and Hermes integration need separate
operational evidence.

To rerun with project test dependencies installed from the extraction
worktree, run the four selectors in this order:

```bash
for stage in source_stage reader_stage belief_stage prototype_path; do
  PYTHONPATH=memorii python -W error -m pytest -q -p no:cacheprovider     evals/source_extraction/test_belief_aware_extractor.py -k "$stage" || exit
done
```

## Outcome

The Level 1 prototype and its staged bilingual class evals are complete.
The graph capability is read-only and outputs remain proposals. Host
qualification and evidence authority are injected. The supplied fixture
rule pack supports a constrained set of bilingual forms with open
evidence candidates outside those forms. The original extraction eval
corpora, prompts, storage and user edits were outside this change.

```yaml
base_revision: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
reviewed_revision: feature-sha256-188bcd5faa0cfe49e19b2fdf9fae9500a8fa6d81a33c1525085ec89b464b6a52
tested_revision: feature-sha256-188bcd5faa0cfe49e19b2fdf9fae9500a8fa6d81a33c1525085ec89b464b6a52
tested_tree_digest: feature digest above covers five new modules and three eval files; installed modules verified against the copied candidate
tree_state: local uncommitted prototype on the pre-existing dirty extraction_evals working tree
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [source-stage, reader-stage, belief-stage, direct-class-path, reused-runtime-regression, scoped-static, identity-hygiene]
passed_local_jobs: [source-stage, reader-stage, belief-stage, direct-class-path, reused-runtime-regression, scoped-static, identity-hygiene]
known_local_failures: [repository-wide Ruff has 48 findings under the local Ruff version]
failure_exclusions: [same 48 file/rule findings reproduced on archived clean base with the same Ruff invocation]
workflow_identities: []
ci_event: not_applicable_offline_level_one
ci_executed_sha: not_applicable_offline_level_one
ci_executed_ref: not_applicable_offline_level_one
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: no CI claim; local Linux Python 3.12.16, workflow uses Python 3.11 for static gates
acceptance_gate_inventory: [installed-stage-evals, installed-regression, scoped-static, identity-hygiene, targeted-independent-review]
github_run_urls: []
pr_head_sha: not_applicable_local_prototype
pr_base_sha: not_applicable_local_prototype
merge_base_sha: not_applicable_local_prototype
required_checks_green: not_applicable_local_prototype
```

## Next action

None for this completed Level 1 operation.
