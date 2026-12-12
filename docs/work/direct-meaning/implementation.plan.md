# Direct meaning trial implementation

- Work ID: direct-meaning-implementation
- Work type: implementation
- Delivery fidelity: Level 1, isolated direct-class experiment with an optional offline reader
- Status: closed for the requested Level 1 trial, both quality screens failed
- Coordinator: Codex
- Created: 2026-12-11
- Last updated: 2026-12-11
- Parent WorkPlan: [Approved design record](design.plan.md)
- Related WorkPlans: [Reconstruction](../vineyard-reconstruction/implementation.plan.md)
- Canonical inputs: [Design](../../design/direct_semantic_qualification.md), direct extraction sources and original reviewed scorer
- Expected outputs: direct trial, focused tests, native fallback comparison and private live command

## Objective, scope and completion contract

Measure wording changes separately from missing source proposals without changing claims, evidence, authorization or grades. One bounded implementation milestone. Require a reachable opt-in, exact parity with the prior fallback on the same 27 messages, direct tests, explicit unavailable data, unchanged scorer, local command and targeted review. No live Luna call by the coordinator, Hermes, graph consumer, persisted state, other worlds, release or CI dispatch.

## Design baseline and sources of truth

`f0fd15d6ebc7fee849ef750d02e644d72049571236d27510c61b59ded3236baa`. No change to authorized meanings. Read AGENTS, PLANS, pipeline, conversation qualification, graph reconstruction, spec, implementation rules, prompt contracts and world evaluation boundaries as mapped by parent. Strict source coordinates and role identities remain independent of learned label comparison. No model acting as authority. No new grammar, domain vocabulary or gold leaks.

## Current state and constraints and invariants

Extraction-recovery HEAD `2577e8248271b558e3bcf4067ca84f72cc8d568b`, upstream merge base `2dab86dbfb1b828ddcedda2edf24bc895ac9de99`. Prior 40 dirty paths including two approved documents pinned in `/private/tmp/memorii-direct-meaning/initial.json`, SHA256 `5bfd8c1b4888afd03998650e5d6bb42992dbc2f6790965e7ad9d3f90a8f5be85`. Preserve inherited files by applying reviewed changes to a detached file copy and comparing before publication. Exclude main checkout entirely.

## Requirement coverage ledger and validation matrix

| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| DQ-01 | Direct capture after binding with per-message active grant | identical controlled results with and without capture, no extra dispatch, no graph mutation or early gold | native 27 receipt parity | native parity verified |
| DQ-02 | Separate stage outcomes, proof and proposal | unavailable traces and real rejection paths | raw stage counts | recorded |
| DQ-03 | Frozen exact scoped source readings, independent authority | wrong receipt, role, direction, citation, attribution, polarity, time, revoked grant, expired capability | unchanged original proofs | controlled checks passed |
| DQ-04 | Open contextual comparisons | unseen types, names, one-way implication, reverse, ambiguous, missing or duplicated pair, full payload isolation | detached names-only strict scoring | implemented, zero real comparisons |
| DQ-05 | Blind proposals, separate scoring | missing endpoints and unpaired links, no promotion, unresolved identity | unmodified scorer | implemented, zero accepted real readings |
| DQ-06 | Local manifest, lazy bounded worker, failure isolation | timeout, missing resource, malformed and duplicate output, overflow, prompt sanitizer, no remote access | offline launch | ran offline |
| DQ-07 | Separate measurements and fixed criteria | check denominators, cases and no changed thresholds | controlled multilingual data separate from actual quality | measured 27, both screens failed, independent contrasts unevaluated |
| DQ-08 | Checked-in contracts, closed scope | prompt conformance, identity mutations, lint, static checks and review | two-tree inventory | reviewed, scoped checks passed |

## Change map and identity and coordinate hygiene

Behavioral only. Runtime capture in `belief_entity_extractor.py`, session and direct loop in `producer.py` and `run_belief_world_evals.py`. Proposed `MeaningProbe`, `MeaningReview`, dedicated evaluation code, local runner and tests. Prompt contracts `source_meaning_read:v1` and `source_meaning_compare:v1` are initial protocol versions with YAML, runtime manifest, conformance manifest and parity checks. Preserve shipped APIs, provider route, Luna prompt, Stanza assets, graph, scorer and labels. No CI, generated data, dependency or allowlist changes intended. Reject planning coordinates on names, diagnostics, paths and protocol IDs. Retain legitimate numerals and free text.

## Change impact and verification closure

Only additive direct experiment changes plus narrow seams in mapped owners. Actual live inventory and pins at closure. Local Level 1 gates include focused eval, prompt tests, static checking and identity hygiene. Linux Python 3.11 PR workflows, six unit shards and benchmark gates are higher-level evidence, no parity assumed. Exclude installed lifecycle, storage, release, packaging or certification claims.

## Migration, rollout, and rollback

Default absent. No persistence or migration. Disable the explicit local opt-in to return to unchanged direct behavior. Keep local execution and provider budgets separate, record failures without retry.

## Assumptions and open questions

Availability of an offline multilingual checkpoint and measured lift are empirical. No implicit download or replacement provider. Independent bilingual validation evidence is separate from the requested 27-message exercise.

## Milestones or experiments and verification commands

Single direct trial. Python 3.12 from the main checkout venv, `PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps`. Use `python -m pytest -p no:cacheprovider` for the focused trial and existing direct owners. Baseline focused controls and identity tests took 2.83 seconds previously. Check strict scorer and source/asset digests, explicit local failures, validator invariants, prompt tests, lint, types and native 27. Report distributions separately from proof. No model performance claim from deterministic controls.

## Progress log and decision log

2026-12-11 LA. Verified frozen source and design. Prepared isolated copy, checked prompt owners and native assets. Completed preflight and matrix consultation before coding.

## Next action

None. The requested implementation trial ended at the predeclared stop rule. Keep the experiment off by default.

## Production_entrypoint_bindings and delegation ledger

Read-only low-effort mapper (Spark role, unavailable by name) verified the parent map against HEAD and inherited bytes, confirmed directly. Searched Python for extractor constructors, `make_session`, `_session`, `session.extractor.extract`, `qualify_candidate`, binder, scorer and meaning prompts. One real eval loop at `run_belief_world_evals.py:493`, one factory at 170, three constructors all evals and zero deployed. Pass authorized messages, scope, policy, actor grants, native selection and existing backend unchanged through `producer.py:181`. Direct loop alone opts in, excluding three replay/source callsites. Two runtime origins, one verified `qualify_candidate(message,candidate,self._qualification)` at `belief_entity_extractor.py:239`, then capture and unchanged resolution/assessment. No preexisting probe. After freeze only, grade using original two scorers at 507 and 511. Prompt ownership uses `runtime_manifest.py`, `memorii/tests/prompt_contract_manifest.py` and `test_prompt_contracts.py`, not the stale documentation path. New prompt/use-site counts to confirm at closure.

Single owner for overlapping runtime and prompt work. Coordinator owns the work record, non-overlapping native execution harness, aggregate evaluation and comparison, deployment of reviewed files and actual run. A targeted Terra test reviewer checks the matrix before implementation.

## Direct trial build and initial evidence

2026-12-11 LA. Test matrix consultation (Terra, read only) requested capture parity, immutable blind input, revoked and stale snapshots, exact pair and scope checks, no proof transfer, precision and failure denominators. Adopted. Terra owned the three runtime files and probe tests until handoff. Coordinator owned distinct direct runner, registration, native adapter and scoring, then took sole ownership after handoff. No overlapping edits. No production deployment.

Confirmed availability of a retained local checkpoint by hash. Used the stopped evaluation image only as a file source. Inference runs in a native Mac process with no credentials. Local llama-cpp-python 0.3.38 and temporary dependencies live outside the project. Weights SHA256 `03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8`, runtime `9344ad0029f4f20cf8bd5f8ffe2023b0798b1749e234e7e909c1bea10638d301`. Pure fallback control under `/private/tmp/memorii-direct-meaning/stanza-control.json` exactly reproduced the earlier output across the 27 cases except token and expiration. Controlled transport failed 81 times, no paid attempts. Both runs had 154/184 mentions, 48/184 typed and 0/146 directed semantic hits, with 69/69 separate proof checks. Real Spanish smoke reading exposed an ungrounded participant, correctly rejected. Controlled tests exercised both languages.

First comparison interrupted after two observations (invalid source binding, expired snapshot). No score or gain inferred. Confirmed the reader may emit a local unresolved reference for a keyed entity when a lookup is incomplete. Capture now restricts substitution to original unkeyed members and excludes unresolved source problems explicitly. Preserved attribution as contextual evidence on the detached copy. Added exact literal comparison with typed value, diagnostic-only role and mismatch categories, branch and correction exclusion. Deadline starts after the real extraction and existing snapshot lifetime remains in force. All 20 initial probe tests passed. Prompt tests 147 passed, three existing skips. Restarted full comparison with evaluation and extraction digest `0e654b4845d4000afe30a673fa96047470cef5065dbf8a497a8c3a204ae6bdc3` and fixed cohort `4e36c3ed6bd43328a2db56f6b73e8450c720e4eda2e39100241568efd490a71d`.

## Candidate freeze and gate scope

2026-12-11 LA. Single runtime and evaluation freeze. Changed file manifest `/private/tmp/memorii-direct-meaning/frozen.json` SHA256 `66b8be4c98f42bd7c32b43c40683ad5f73bf52f6ee21d15d3bb3856a897e71e9`. All 16 non-plan file hashes pinned and checked against the inherited diff. Added separate diagnostic function for already annotated contrasts. No independent adjudication or held-out test run. This plan alone can move until closure.

Frozen native direct control matched every original result except random token and snapshot expiry. The replay and graph consumer remain disconnected. The original trial kept the exact scorer. All 174 focused tests passed in 11.98s. Changed Python files pass lint. Scoped runtime type checks and identity checks passed. Full static checks reproduced exactly 49 lint findings and two type errors and one warning in inherited files, confirmed by identical logs after normalizing checkout paths. Full workflow evidence is outside this isolated trial. Local review requested for the direct execution boundary while native timing evidence is collected.

## Review and verified implementation

2026-12-11 LA. One read-only Terra reviewer inspected the direct path and source boundary at the initial freeze, then only the resulting export delta. Confirmed one P2, changes_required, report isolation, tier 2. The original direct report would include serialized baseline cases when passed directly to the generic writer. Resolved with `direct_meaning_report.save_trial_summary` for both launchers, documented API and an export regression covering the entire controlled sequence. Only aggregate scores, digests, anonymous per-position changes and diagnostics survive. Ordinary extraction report behavior is unchanged. The reviewer found the delta resolved. No unresolved priority findings at this scope. Original private extraction traces remain separate. The in-progress direct run uses the same captured code. Its temporary private report is reduced atomically with that exporter at completion and compared with the separate control.

The final 17-file non-plan freeze is `87ba940fdfa12bce87306e07c007f7500c75f092d1ff078ab5e40136c9a85917`. No changes to code in the evaluator and extractor digest during the full trial. Changed surfaces relative to the 40-path inherited checkout follow.

| Owner | Changed files |
| --- | --- |
| Core semantic ingestion | `belief_entity_extractor.py`, `belief_entity_meaning.py`, `belief_entity_meaning_contracts.py` |
| Prompts | `core/prompts/runtime_manifest.py`, `prompts/source_meaning_read/v1.yaml`, `prompts/source_meaning_compare/v1.yaml`, `tests/prompt_contract_manifest.py`, `tests/unit/core/test_prompt_contracts.py` |
| Direct evaluation | `belief_worlds/producer.py`, `belief_worlds/meaning_trial.py`, `belief_worlds/local_meaning_reader.py`, `run_belief_world_evals.py`, `direct_meaning_report.py`, `score_meaning_contrasts.py`, `test_direct_meaning_trial.py`, `test_meaning_probe.py`, `README.md` |
| Work record | This plan. No product design, evaluation label, scoring, inherited proposal, deployment or configuration edits |

The opt-in `run_direct_meaning_trial` validates control pins before live key use and delegates to `_vineyard_extraction_report`. A single `run_direct_messages` loop calls the same extractor directly or through `MeaningProbe.extract`. Only `producer.make_session` installs the observation hook. Probe rendering loads two registrations. The read sees the message and language. The comparison sees only the message and eligible pairs. Existing qualification emits the same member diagnostics and evidence. No new runtime graph writes, deployment roots, or host entry points. Native comparison time counts separately from original provider bounds. Saved raw evidence and diagnostics remain separate. Source labels digest `c402bf64e3e61d61b17cfa4b2195941a780da289c07215092e955539abb36ba3`. Unchanged strict scorer file `55f741710bfa94c60cf2f440012537ab388880a62ad7064e6a3f66bb85efcf76`.

### Local verification

Command working directory was the frozen extraction tree, or `memorii/` for package checks. Mac Python 3.12.16, pytest 9.2.0, Ruff 0.17.6, Pyright 1.1.414. Environment in this plan. Success is exit 0.

- `python -W error -m pytest -q -p no:cacheprovider evals/source_extraction/test_direct_meaning_trial.py evals/source_extraction/test_meaning_probe.py evals/source_extraction/test_belief_entity_mentions.py evals/source_extraction/test_belief_aware_extractor.py evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_vineyard_isolation_scores_the_extractor_without_the_replay_consumer evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_reviewed_score_accepts_unseen_labels_and_checks_qualification_on_the_exact_citation --tb=short` passed 174 on the final freeze in 13.03s.
- `python -W error -m pytest -q -p no:cacheprovider tests/unit/core/test_prompt_contracts.py` from `memorii/` passed 147 with 3 existing skips. No changes to the original contract checks for existing models.
- `python -m pytest -q -p no:cacheprovider` on the two focused direct scoring tests and `memorii/tests/unit/tools/test_identity_hygiene.py` with `-k 'vineyard_isolation or reviewed_score or fixed_coordinate_corpus or behavioral_protocol or retired_requirement_coordinates or vineyard_serialized_report'` passed 118, 61 deselected. This overlaps two of the direct tests.
- `python -m ruff check --no-cache` on all changed Python files and `pyright --pythonpath "$python"` on the three runtime files and prompt registration passed. `python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json` from `memorii/` passed.
- From `memorii/` the unfiltered `python -m ruff check --no-cache memorii tests` and `pyright --pythonpath "$python"` returned 1 on both the starting and final runtime sources. The exact same lint log and path-normalized type log show inherited findings outside this change. See `/private/tmp/memorii-direct-meaning/{inherited-,}{lint,types}.log`.
- `.github/workflows/pr-gates.yml` SHA256 `081ebf27dcbf56846e9c9cef9a6d5d2c8b2e60e8f5179fc13c0af69087315e3d`. Static analysis runs on Ubuntu Python 3.11, unit shards 0 through 5 use the deterministic plan and per-shard timing JSON. Aggregate unit gates also depend on package, platform, host, durable, integration and timing jobs. These broad jobs are not evidence for this direct-class-only experiment. Neither CI nor any host path was invoked. Full gates deferred to a separately authorized integration.

## Trial outcome and closure

2026-12-11 LA. Verified publication to the existing `codex/extraction-recovery` checkout. Compared all 40 inherited changed paths with the starting inventory and all 18 implementation paths with the isolated copy. 54 dirty paths including this plan. No git staging, commit, push or change to another checkout. The test scope is the 27 isolated English messages including the question and signed release. There was no replay, live provider, test split, other world, agent harness, or write to the graph.

- Disabled control via `python -u evals/source_extraction/run_belief_world_evals.py --world vineyard --language en --extract-only --backend fallback --model gpt-6-luna --config /private/tmp/memorii-vineyard-replay/english-stanza.json --assets /private/tmp/memorii-eval-open-assets-verified --output /private/tmp/memorii-direct-meaning/stanza-final-control.json`. Compare the previous `/private/tmp/memorii-vineyard-mention-coverage/stanza.json` and the new `/private/tmp/memorii-direct-meaning/stanza-final-control.json` separately from the experiment.
- Native trial invoked `run_direct_meaning_trial(BUNDLE_ROOT, settings, assets, approved_source_digest)` on the same verified bytes. Reproduction via `sh /private/tmp/memorii-direct-meaning/run-stanza.sh`. Output `/private/tmp/memorii-direct-meaning/stanza.json` SHA256 `adeba6267b882234bb46dc507a518265d0cdaa45b7f35fcd559a1b8607d14c92`. Summary export with mode 0600. Checked all 27 original results excluding only random snapshot token and expiry, all scores, attempt totals and all identity fields against the frozen disabled control. Identical. 25 opening, 1 question and 1 signed release. Three controlled provider failures per message, exact 81 attempts, zero paid attempts.
- 27 local Qwen requests in 1474.15 s total. First call 52.39 s, warm p95 91.33 s, peak worker RSS 6,239,584,256 bytes. All returned. 18 failed source binding. 9 were withheld by the shared grant or snapshot guard. The latter cannot be broken down from the available diagnostics. No validated blind input for the second step and no comparisons attempted. Both feasibility screens failed. All 27 names-only views therefore retained their original output and every unavailable blind result contributed an empty prediction. This does not measure the semantic comparator's accuracy.
- `sh /private/tmp/memorii-direct-meaning/run-luna.sh` passed shell syntax, environment, entrypoint import and pre-credential control pin verification on the published tree using a stop before secret lookup. The first user run writes `/private/tmp/memorii-direct-meaning/live-luna.json`. Subsequent runs preserve prior reports with timestamp suffixes. No live grades claimed. Defer paid comparison while the local reader has no validated inputs.
- Limitations. Independently adjudicated pairs in English and Spanish have not been measured. Controlled examples only establish mechanics. The experiment is closed at its stop rule with no promotion. The source-only pass would need more precise per-field diagnostics to determine which pointer failed, and separate grant and snapshot reasons, before another design iteration. Retain strict exact binding and original snapshot lifetimes.

| Metric | Baseline | Names only | Blind only |
| --- | ---: | ---: | ---: |
| Exact mentions | 154/184 | 154/184 | 0/184 |
| Exact types | 48/184 | 48/184 | 0/184 |
| Type accuracy on exact spans | 48/154 | 48/154 | undefined |
| Distinct predicted spans | 305 | 305 | 0 |
| Typed precision | 48/309 | 48/309 | undefined |
| Both endpoints | 81/146 | 81/146 | 0/146 |
| Directed candidate | 2/146 | 2/146 | 0/146 |
| Strict direction and meaning | 0/146 | 0/146 | 0/146 |
| Directed precision | 0/9 | 0/9 | undefined |
| Exact cited / qualified cited | 0 / 0 | 0 / 0 | 0 / 0 |

The original route emitted 20 proposals including non-binary values. 14 qualified, 13 proposed additions, 1 held for review. Four unsupported source forms and two unsupported action forms remained unverified. Separate source-evidence checks passed 69/69. The strict relationship misses break down as 65 missing endpoints, 79 absent links and 2 semantic mismatches. The original producer has little room for name substitution alone. None of the 34 expected tasks or the property labels is claimed as evaluated by this scorer.

```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b plus frozen.json
tested_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b plus frozen.json
tested_tree_digest: 87ba940fdfa12bce87306e07c007f7500c75f092d1ff078ab5e40136c9a85917
tree_state: dirty with pinned inherited changes plus 17 changed files and this work record
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [direct_class, prompt_contracts, identity, changed_lint, scoped_types, fallback_trial]
passed_local_jobs: [direct_class, prompt_contracts, identity, changed_lint, scoped_types, fallback_trial_execution]
known_local_failures: [blind_screen, names_screen, inherited_full_ruff, inherited_full_pyright]
failure_exclusions: [identical_inherited_static_findings_outside_changed_files]
workflow_identities: [pr-gates.yml@081ebf27dcbf56846e9c9cef9a6d5d2c8b2e60e8f5179fc13c0af69087315e3d]
ci_event: none_direct_local_trial
ci_executed_sha: null
ci_executed_ref: null
remaining_validated_p1_p2: []
remaining_blocks_approval: [failed_feasibility_for_promotion]
remaining_changes_required: []
local_ci_parity: false
acceptance_gate_inventory: [original_parity_pass, no_authority_change_pass, names_screen_fail, blind_screen_fail, independent_contrasts_unmeasured]
github_run_urls: []
pr_head_sha: null
pr_base_sha: null
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: false
```
