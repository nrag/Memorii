# Direct source discovery implementation

- Work ID: source-discovery-implementation
- Work type: implementation
- Delivery fidelity: Level 1 direct-class design experiment
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: [Design](design.plan.md)
- Related WorkPlans: [Direct meaning trial](../direct-meaning/implementation.plan.md)
- Canonical inputs: [Source discovery](../../design/source_discovery.md), SHA256 `34526d5c4e35833fc700fc2a0fb2a80ad082c6e04bcba18b621336f2816ec173` and [pipeline](../../design/entity_extraction_pipeline.md)
- Expected outputs: direct CLI, instrumentation, indexed codec, reports and local verification

## Objective, baseline and scope

One bounded end-to-end milestone. An evaluator can observe the real direct class without changing its ordinary output, and compare a separately authorized source-indexed proposal against that control. No hardcoded domain labels, language grammar or gold input. No change to qualification, scorer, storage, task semantics, updater or deployment. The authorized runnable scope excludes Hermes, other worlds, held-out or live runs. No adoption claim. Existing clock, reads, journal and independent proof remain authoritative. Disable the selector for rollback. No migration, commit, PR or workflows.

Use the parent design's requirements and attack matrix. Reviewed AGENTS, PLANS, governing spec, implementation rules, prompt contracts, graph reconstruction, reader trial, world evaluation, static tooling and certification boundaries. No external semantic decision or deviation. Initial branch codex/extraction-recovery HEAD `2577e8248271b558e3bcf4067ca84f72cc8d568b` with 57 preexisting dirty files, upstream merge base `2dab86dbfb1b828ddcedda2edf24bc895ac9de99`. Status and byte inventory `/private/tmp/memorii-source-discovery-impl/initial.json` digest `12e0892050a3c77cfdadeed56a6c8938e804cfbaa44e1400b939bf59e85a244b`. Use an exact tracked and nonignored file copy in sibling candidate/, compare source before publication, preserve every inherited edit. Main checkout excluded.

## Requirement coverage and tests

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| SD-01 | Explicit direct root only | CLI denials, real class off/on | ordered 27+27 parity | verified locally |
| SD-02 | Per-call trace from raw to return | missing, partial, collisions, caps and denial | native coverage | verified locally |
| SD-03 | Open indexed response and renderer | EN/ES/mixed SDK, nested, repeats, unsupported forms | registration and sanitizer | verified locally |
| SD-04 | Exact sealed projections | swapped spans, group atomicity, strict proof | independent statement score | verified locally |
| SD-05 | Quota, authorization and failure | revocation, fallback, no-dispatch on invalid input | journal bounds | verified locally |
| SD-06 | Paired diagnostics with frozen strict scores | injected loss, identity, unavailable and control comparisons | measured cohort | verified locally |
| SD-07 | Docs, hygiene and scope | typed name mutations, frozen targeted review | applied diff | verified locally |

## Production_entrypoint_bindings and change map

Spark-role low-effort code mapper preflight checked the [existing invocation ledger](design.plan.md) at HEAD plus 57 paths. Confirmed one eligible E/run_belief_world_evals.py main -> _vineyard_extraction_report -> _Execution._session -> E/belief_worlds/producer.make_session -> direct class constructor, E/belief_worlds/meaning_trial.run_direct_messages. Exclude sibling probe and three replay session sites. E is evals/source_extraction. C is memorii/memorii/core/semantic_ingestion. Entry carries scope, authorized envelopes, model grant, asset and selection digests, actor and qualification policy, clock and SDK. Return via both existing scorers after freeze. No deployed caller by design. Maintain the parent composition bindings, test denied siblings before credentials and every terminal disposition.

## Identity, verification and delegation ledger

Inherit the exact design ledger, attack family matrix, gate owners and hashes. Behavioral names only. New C/stanza_only_position_graph.py and source_position_graph:v1 YAML, runtime_manifest and prompt_contract_manifest registrations, E/test_source_position_graph.py owned by Terra codec writer only. Coordinator owns nonoverlapping invocation and diagnostic changes, C/belief_entity_discovery.py, native hooks, transport and extractor, E/belief_worlds/discovery.py, E/test_source_discovery.py and documentation. No dependency, committed fixture, migration, timing or CI label changes. CI static-analysis Python 3.11 and six unit shards mapped in pr-gates.yml. Run focused direct feature, contract and hygiene suites and repository static commands locally. No agent integration or hosted release gates at this fidelity. Existing parent controls 118 and 180 cases including overlapping controls. Test reviewer (Terra, read-only) endorsed matrix and requested explicit limits, two real fallback runs and direct controlled-origin proofs before coding.

Verification from root with Python 3.12.16, PYTHONDONTWRITEBYTECODE=1 and PYTHONPATH=memorii:evals/source_extraction plus external native-deps. Use `python -W error -m pytest -p no:cacheprovider` on new tests and adjacent suites. Require exact pre/post dispositions or explicit incomplete traces and unchanged controls. Native command twice, first with selector absent then `--discovery observe` and distinct private `--output` paths.

```sh
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps; /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -W error evals/source_extraction/run_belief_world_evals.py --world vineyard --extract-only --backend fallback --config /private/tmp/memorii-vineyard-replay/english-stanza.json --assets /private/tmp/memorii-eval-open-assets-verified
```

## Progress, blockers and next action

- Phase evidence. The coordinator landed the direct observer, transport, bindings, class and tests in the candidate. One bounded Terra writer implemented only the codec, registration and prompt tests. A second Terra writer handled the detached metrics and tests. The coordinator verified the handoffs, bounded registration and traces, and integrated both paths. No writer edited another slice concurrently.
- An initial native comparison preserved all results but lost a trace when two raw candidates shared an ID. Retain the generator alternatives before constructing a strict proposal. The rerun has 27 complete traces. The independent evidence stage accounts for both returned direction matches. Native proposals cover zero of 146. No change to either strict scorer.
- Targeted frozen review. The 18-file executable manifest at /private/tmp/memorii-source-discovery-impl/frozen.json has SHA256 `c6171f031f803041138b357343d3c72e2fe36b15c93d754714ee78b24bfc104a`. Direct and adjacent tests passed 220, prompt and identity passed 329 with three existing no-structured-input skips. Changed package modules pass focused Pyright, repository identity scan passes. Comparing unchanged and revised trees shows 49 to 48 Ruff findings and identical two errors and one warning in repository Pyright.
- The read-only Terra correctness reviewer withdrew an initial retry concern (P2, changes_required, verification, tier 1). Classified unsupported on the authorized path. In C/stanza_only_luna_transport.py only a completed model-matched response can reach the adapter. Failed/cancelled or SDK retry exits occur before parsing, and a rejected completed graph is terminal. A second parsed batch cannot follow a parsed rejection. No confirmed review blockers.

## Verification and closure

- Confirmed P2, changes_required, verification, tier 1, resolved. A paired SDK double on all messages with real Stanza found three false authority differences. Each arm binds conversation and versioned-slot proofs to a different selection digest. Check the proof against that arm before comparing all remaining proof fields. Negative tests preserve wrong-arm and issuer rejection. A second 54-response simulation gave 27 comparable pairs with 69/69 in each arm. Identical one-mention responses kept the control because neither improvement nor a comparable pair precision was established. Files `sdk-double-{observe,indexed}.json` are local SDK doubles only, even though the SDK injection exercises the live transport branch.
- Tightened diagnostic isolation by dispatch ordinal and origin, preserved original invalid member dispositions on whole-graph rejection and recorded nested parents. No change in authority or scorer. A test caught an in-flight code edit via the implementation digest. Discarded the incomplete test and reran it on frozen inputs. Final delta review by the same read-only Terra reviewer found no material issues. Reviewed manifest `review-final.json`, SHA256 `678b43412a4ce46172063bfe37ac5679668da5bb57fb971f18d666c057b1c676`. No open product or scope findings.
- Candidate artifacts under `/private/tmp/memorii-source-discovery-impl`. Use `paths.json` for the 20 paths (18 executable/test/registration files, README and this plan). Eight paths include preexisting changes. The tested tree digest hashes compact sorted JSON of the HEAD and the map of all 68 inherited or new working file hashes except this self-referential record. The direct evaluator's runtime code pin is `06008b5155c06e6b4b8ad89691233ebb9ac164fd4c5ad819b766f680c201cca6`. Staging inventory compared against the original 57-file inventory. Source-level changes are confined to the explicit direct hook, existing classes, the indexed prompt and registration, diagnostic/report identity fields, tests and documentation. No changes to world data or the memory accumulation benchmark.
- Native pair using the command above via main() with graph request logging. Reports `verified-off.json` SHA256 `baab24b620f0b1cc1121337cc0d1e1c21ee52b62b3cf94c44580735fd73ed638` and `verified-on.json` SHA256 `01e7cc0933bccb17db53560bf2232d83740d244dc7388d38ce092cdfcab88a6a` returned exit 0. Compared entire outputs excluding only discovery, snapshot token and expiry. Each arm made identical 27 snapshot and 27 entity calls and zero proposition calls (scope and ordered keys digest `d251b072535b91bd9b5c5e36c0cd36f304a6024d6711da410a32b45ea6c5ad5b`). Each made 81 controlled dispatches, 27 native calls and zero live attempts. Observed p50/p95 per source 119/138 ms on this machine. Unknown token usage. All 189 stages observed. All 69 source checks matched, 154/184 exact spans, 48/154 also typed. Zero strict semantic, exact citation or qualified citation hits from 146. The 65 initially correct mention positions covered 11 expected pairs before augmentation. After augmentation 152 covered 77. Four distinct proposed pairs, zero correct at generation, selection, binding or verification. Independent proof gave two direction matches without exact semantics. Interpretation is limited to diagnostic coverage. The indexed arm's real provider quality remains unknown.
- Local focused commands, exit 0 unless marked. Python 3.12.16, pytest 9.2.0, Ruff 0.17.6, Pyright 1.1.414. With the same env as the native command, from checkout root the direct tests passed 223 (`allfeat.log`). From memorii/ the contract and hygiene tests passed 329 and skipped three existing prompts without structured input (`gatefinal.log`). The identity command and changed production modules passed (`checktools-final.log`). The new eval and codec files pass focused Ruff.

```sh
/Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -W error -m pytest -q -p no:cacheprovider evals/source_extraction/test_direct_meaning_trial.py evals/source_extraction/test_meaning_probe.py evals/source_extraction/test_belief_entity_mentions.py evals/source_extraction/test_belief_aware_extractor.py evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_vineyard_isolation_scores_the_extractor_without_the_replay_consumer evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_reviewed_score_accepts_unseen_labels_and_checks_qualification_on_the_exact_citation --tb=short evals/source_extraction/test_source_discovery.py evals/source_extraction/test_discovery_metrics.py evals/source_extraction/test_source_position_graph.py
cd memorii
python -W error -m pytest -q -rs -p no:cacheprovider tests/unit/core/test_prompt_contracts.py tests/unit/tools/test_identity_hygiene.py --tb=short
python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json
python -m pyright --pythonpath /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python memorii/core/semantic_ingestion/belief_entity_discovery.py memorii/core/semantic_ingestion/belief_entity_extractor.py memorii/core/semantic_ingestion/stanza_candidate_extraction.py memorii/core/semantic_ingestion/stanza_only_luna_transport.py memorii/core/semantic_ingestion/stanza_luna_fewshot_adapter.py memorii/core/semantic_ingestion/stanza_only_position_graph.py memorii/tools/identity_hygiene.py
```

Workflow inventory in addition to the parent ledger. Read `.github/workflows/pr-gates.yml` SHA256 `081ebf27dcbf56846e9c9cef9a6d5d2c8b2e60e8f5179fc13c0af69087315e3d`. Static and unit shards use Ubuntu, memorii/, Python 3.11 and dev plus linguistic dependencies. Shards 0 through 5 add isolated compiler 3.12 and MEMORII_SOURCE_REVISION, verify tests/ci/unit-shards.json, run one shard and upload unit-shard-N-timings.json for the aggregate. Scope is the local direct experiment only. Hosted workflows, Python 3.11 parity, full unit shards containing host tests, package smoke, installed behavior, durable storage and release gates are outside this milestone. No timing artifacts, credentials, validation or held-out inputs used. The following baseline failures remain outside this diff.

- `python -m ruff check memorii tests` returned 1, 48 findings (49 before, all 48 on untouched files). See before.ruff and final.ruff.
- `python -m pyright --pythonpath /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python` returned 1. Same two errors at memory_evolution_runtime/native_session.py:248 and memory_evolution/source_graph_parser.py:173 plus one export warning at memory_evolution/__init__.py:499 before and after, compared after root path normalization. See before.pyright and final.pyright.

```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: 678b43412a4ce46172063bfe37ac5679668da5bb57fb971f18d666c057b1c676
tested_revision: 678b43412a4ce46172063bfe37ac5679668da5bb57fb971f18d666c057b1c676
tested_tree_digest: 2ea75066eb81eefdd7efe35dc57cf0b27d549c30a09b5c7c9edec73be6cf9052
tree_state: local_uncommitted
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [direct, contracts, native_parity, controlled_pair, identity, changed_module_checks, targeted_review]
passed_local_jobs: [direct, contracts, native_parity, controlled_pair, identity, changed_module_checks, targeted_review]
known_local_failures: [repository_ruff, repository_pyright]
failure_exclusions: [inherited_untouched_files_outside_direct_path]
workflow_identities: [pr-gates.yml]
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: false
acceptance_gate_inventory: [source_discovery_direct_class]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: not_applicable
```

## Next action

None. The Level 1 implementation is complete. A new paid provider comparison requires operator initiation.
