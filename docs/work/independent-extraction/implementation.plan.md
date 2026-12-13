# Independent direct extraction experiments

- Work ID: independent-extraction-implementation
- Work type: implementation
- Delivery fidelity: Level 1, local direct-class research only
- Status: complete
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: design.plan.md
- Related WorkPlans: ../relationship-guidance/implementation.plan.md
- Canonical inputs: ../../design/independent_extraction_trials.md and its linked contracts, AGENTS.md, .agents/PLANS.md, memorii_spec section 16.8 and IMPLEMENTATION_RULES
- Expected outputs: runnable opt-in experiments, operator command, tests and direct comparison

## Objective, scope and constraints
The user requests three independent experiments against the unchanged catalogue. No grammar or domain label rules, no weaker validation, scorer changes, live calls by the implementer, other worlds, storage or host integration. One bounded vertical milestone. No release, compatibility, broad host CI or operational verification. Baseline codex/extraction-recovery 8e921341fb899c062ce2c2b59e18c4c3d9426573. Stage in /private/tmp/memorii-propositions/candidate from git archive. Do not edit the unrelated main checkout. Coordinator owns integration and evidence. Use inherited models for mapping and reviews. Limit two correction rounds per boundary, escalate only unresolved authority.

## Identity and verification
Use behavioral names for source modules, v1 prompts, CLI, receipts, tests and reports. Register all prompts in package and test manifests and conformance model table. Extend identity_hygiene direct path sets and mutation coverage. No planning coordinates in durable names, generated schema, fixtures or pins. Existing usage, model and source limits remain. No new dependencies, migrations, workflows or golden labels. Candidate includes implementation digest, selection and prompt registration chain. See the design's verification matrix and ../relationship-guidance/entrypoints.md for existing ownership.

## Design baseline, impact and verification closure
The frozen parent review plus entrypoints.md define triggers, negative paths, CI inventory and existing callers. Implement only the direct opt-in. Map each of the six parent requirements to a post-change result. No checkout changes outside the defined slice, including existing experiment stash and main checkout. No migrations or switch to new defaults. Remove --experiments to roll back. The only operator-visible changes are this command and additional JSON reports under its private run directory. No unresolved semantic decisions.

## Requirement coverage ledger
- Isolation. Explicit mode, current grant and precise registrations through trial, direct reader, session, before graph advance. Test single primary and fallback, denial, forks, history and drift. Existing controls must remain identical on fixed replies.
- Recovery. Strict isolated adapter capture, duplicate handling, redacted receipt and partition split. Test successful and unavailable halves, unsupported votes, wrong model, filtering and malformed input. Measure newly available messages separately.
- Typing. Narrow prompt with explicit no-op. Preserve all links and references, test dense membership, unsafe edits and protected slots.
- Propositions. Validate membership, evidence, attribution, reused slots and provenance, strict new-link verification. Measure same-frame pairs, actual directed pairs and new-only scores before and after screening to exclude inherited links. Include split frames, reverse direction and unsupported controls.
- Measurement. Verify usage, bound receipts and paired cohorts, distinguish newly available from paired. All 27 in direct controlled run and both external control fixtures. No paid traffic, no accuracy claim.
- Registration. YAML, registered identity, examples and model table verified with prompt and hygiene tests, scans and dry runs. No changed expected labels.

## Delegation, identity and change map
Preflight mapper produced entrypoints.md on the archive. Package prompts and contract tests, candidate functions and their tests, dispatch and direct tests have separate sole writers using inherited models. Coordinator owns direct evaluation, identity scan, docs, integration checks, acceptance and transfer. Parent identity ledger applies.

The following ownership boundaries were frozen before edits.
- Coordinator owns discovery_session.py, all eval files except delegated tests, hygiene, docs and comparison. Use ContextTrial(experiment_registrations=(types,frames,project digests)). Mode experiments.
- Prompt owner extends relationship_prompts.py with TypeReply, FrameReply, Frame, Participant, ProjectionReply, Projection and parse_types/parse_frames/parse_project accepting str. relationship_contract and render_relationship support types, frames, project. Frame wire for project is frame.model_dump(mode="json"), index implicit by one-based position.
- Dispatch owner edits belief_entity_discovery.py, belief_entity_extractor.py, context_dispatch.py and adds experiment_review.py. TrialOutput adds frames: tuple[Frame,...], frame_indices: tuple[int,...] (one per forwarded link, including subsequent binder rejections), clears on revoke. Save no unauthorized pending payload. Experimental variants keys recovery (attempts verify,verify, views mentions, screened or partial), typing (attempt types, view typed), propositions (attempts frames, project, verify, views combined,screened). Keep attempts initialized dependency_unavailable, no_candidates for successful empty, reused_control for explicit successful reuse. Local mentions produced on eligible adapter failure; on primary success reuse raw as mentions. Screened reuse only if full control screen successful (reused_control=True, both attempts reused_control, copy decisions/new_links); recovery split uses first ceil(n/2), remainder, new_links=control.new_links, decisions only from completed partitions, partial view iff one succeeds. No links on mentions recovery. Propositions copy exact catalogue.trace(), overwrite with receipts when combined; rejections by frames, project, links; same verify_changes. Honor trial.active authorization and pre/post including revocation.
- The domain writer owns these experiment_candidates.py functions.

```text
recover_mentions(message: SourceMessage, raw: ExtractionResult, mentions: tuple[tuple[str,int,str],...]) -> tuple[ExtractionResult,tuple[str,...]] (quote,occurrence,label; dispatch only forwards strict graph entities on validated final adapter rejection, duplicate IDs already blocked).
prepare_typing(catalogue: Catalogue, screened: ExtractionResult) -> TypeBatch with .empty bool, .observation() dict and .apply(reply: TypeReply) -> ExtractionResult.
bind_frames(catalogue: Catalogue, reply: FrameReply) -> tuple[tuple[Frame,...],tuple[str,...]].
project_links(catalogue: Catalogue, frames: tuple[Frame,...], reply: ProjectionReply) -> tuple[Discovery,tuple[int,...],tuple[str,...]] (indices of selected frames per forwarded Link, redacted reasons).
```

The dispatch writer owns partition verification. New extractor modules are in memorii/memorii/core/semantic_ingestion/.

## Verification commands
From candidate use the project .venv/bin/python 3.12 with PYTHONPATH pointing to memorii, evals/source_extraction and the existing native-deps. Disable bytecode. Run python -W error -m pytest -p no:cacheprovider -q for affected direct tests, then contract, transport, identity and runtime tests in memorii. Run static tooling and both documented benchmark smoke commands with temporary output. Verify the actual launcher on local Stanza with controlled SDK, followed by --check on the checkout. Compare static failures against preexisting baseline. No claims about CI or operational quality.

## Progress and evidence
2026-12-12. Verified pre-edit code digest f0499cf60684e1477e5b872a7dd54dc215ba2b30a209f4d58268f394fad715ae against local guidance run. Four terminal adapter rejections, source_only, zero entities or relationships returned on those inputs. Verified workflow digest against entrypoints.md. Build from the clean extraction worktree only.

## Completion contract and review
One direct experiment milestone. Require positive and negative deterministic evidence, closure of confirmed P1/P2 defects and targeted review of frozen paths. Record wider static and CI gaps. Live evaluation is a separate operator action.

## Next action
Operator may run the direct Luna command for measured live results.

## Milestone evidence and handoff
2026-12-12. All three slices assembled. Prompt writer registered all three contracts and tested representative valid/invalid observations, candidate writer implemented the four domain helpers, dispatch writer connected authorization, calls, redaction, verification and testing. Coordinator wired direct session and output, inherited-link exclusion, arm-specific availability and cost auditing. The preflight map now has one direct caller per opt-in binding. The shared ContextTrial invokes review_mentions once on extract and review_experiments only after catalogue success. review_experiments calls _recover_screen, _type_mentions and _propositions independently. Discovery.screen and validate_decisions remain authoritative. All views only reach ContextRun.grade after freeze. Earlier non-frozen tests rejected source edits during the run, as required. Re-running on fixed inputs.

Local preview under /private/tmp/memorii-propositions/direct-relations.HXkbdOK6 used real Stanza and a controlled SDK. 27 source stages, one local recovery (2 mentions), one successful split, 25 typing and 26 frame completions. All-affirmative fake verifier failed the false controls as intended. Preexisting 15 prompt/example identities unchanged, including earlier guidance selection on the previous base. First review implementation digest ceea81e1015ed899310633e6efe7fca0059a16ba54097d95da238c518d993191. No outcome evidence from live calls. Targeted Level 1 review of runtime and report surfaces pending.

## Reconciliation and targeted review

The runtime and comparison reviewers inspected manifest b2c6afa2cc6337076244d2e71a64893aab9ebe33a734515fe80099e815ee0108. One confirmed tier 2 P2 / changes_required / runtime data integrity defect. A rejected provider label was visible at received on an otherwise valid response or abstention. Both new tests failed on that snapshot. Redact rejected transport and binding rows and their descendants before publication in the experiments profile, preserving occurrence offsets, generated keys, reasons, original source behavior and valid siblings. The runtime reviewer independently reran the two passing tests on the corrected candidate. Comparison reviewer found no defects, confirmed the earlier preview digest must stay separate. The pre-correction full controlled run direct-relations.hwFtDd5z used the reviewed digest and passed both controls. No live model was used. The temporary provider initially raised NameError after a change to simulate the negative controls. Corrected only the local double and restarted in a fresh directory.

Corrected snapshot /private/tmp/memorii-propositions/ready has 25 code, prompt, evaluation and test paths, manifest 5528c7620bb415819128dbdfa3ad0593bb62cfec6d6b80557b6b96046a4270c1 and direct implementation digest 251af9b64878eb1a227bf9804de34c0b69c8010f6b6e414bbf00937eb3a570f5. Three changed paths versus first review (belief_entity_discovery.py, test_experiment_dispatch.py, test_experiment_comparison.py). Design review SHA precedes removal of trailing spaces on one blank line. No contract changes. The unchanged A+B selection on prior inputs is 1fd9ff5120b711df9bdbdba861e2e128addd9ec7b18c291da3e656842054864c. All fifteen preexisting registration and example pairs matched the saved run. Checked source ownership and scope against the complete candidate diff. No new caller on default paths.

## Validation ledger

Commands run with Python 3.12.16, pytest 9.2.0, Ruff 0.17.6 and Pyright 1.1.414 on the Mac. All output paths are under /private/tmp/memorii-propositions. The archived inputs were taken from the clean extraction worktree, and the local verification runs included the staged experiment edits. No git remote or external qualification action.
- From memorii, python -W error -m pytest -p no:cacheprovider -q tests/unit/core/test_prompt_contracts.py tests/unit/tools/test_identity_hygiene.py tests/unit/core/semantic_ingestion/test_stanza_only_{luna_transport,candidate,runtime}.py passed (430 passed, three skips, contracts.log). Prompt registration and field mutation tests exercise the changed paths.
- Identity scan from root with python -W error -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json exited 0. Ruff passed on the new and changed direct evaluation files. Existing package-wide python -m ruff check --no-cache memorii tests and pyright --pythonpath pointing at the project interpreter still exit 1. Normalized diagnostics identical to the baseline (47 lint items, two type errors and one warning). The four direct reporting modules have no Pyright findings. Including the runner with its updated usage message reproduces seven preexisting possibly-unbound reports at the same lines.
- Both dry-run commands from docs/development/static_tooling.md with separate storage roots smoke-sim and smoke-runtime exited 0. Unchanged results from baseline for each suite. Simulated llm and hybrid 10/10 each, unrelated rule mode 0/10. No certification conclusion. Linux CI, host execution, real provider accuracy and independent reproduction are outside the local contract.
- From root, python -W error -m pytest -p no:cacheprovider -q evals/source_extraction/test_{guidance_*,relationship_*,context_*,discovery_metrics,source_discovery,statement_trial,statement_comparison,provisional_graph,belief_world_replay,belief_aware_extractor}.py passed, 310 tests (direct.log). This includes the two earlier interrupted receipt checks on a frozen tree. This regression run predates only the experiments-specific redaction delta.
- Final operator proof at direct-relations.bURBGjTm, executed bash evals/source_extraction/run_relationship_discovery.sh --experiments from the corrected snapshot with isolated SDK double and real Stanza. Reports pinned to 251af9b64878eb1a227bf9804de34c0b69c8010f6b6e414bbf00937eb3a570f5. Zero network calls. All 27 direct steps ran, opening 25 and two separate 26-message histories. 27 primary, 183 reviews and two control dispatches reconcile. Both bilingual controls, graph construction and reconstruction checks passed. Injected adapter failure yielded two valid mentions. One injected output limit yielded two complete partition votes. Neither rejected marker was present in the report. Typing ran on 25 eligible messages and propositions on 26. The intentionally incomplete original cohort yielded inconclusive paired quality. This proves mechanism only.
- The extraction checkout reproduced comparison.json byte for byte via python -W error -m belief_worlds.relationship_comparison on the final operator proof. bash /private/tmp/memorii-relations-trial/run-experiments.sh --check exited 0 using the actual Mac configuration without an API call. The wrapper selects gpt-6-luna and checks the above digest. It contains no key.
- From root, python -W error -m pytest -p no:cacheprovider -q evals/source_extraction/test_experiment_*.py passed, 41 tests (final-experiments.log). The only subsequent difference was import grouping in the dispatch test. Both redaction tests passed again on that exact grouping and the operator run exercised the resulting digest.

## Outcome

All six requirements implemented and locally verified at Level 1. No changes to the strict scorer, corpus, baseline prompts or qualification. Reviewed and reconciled 29 paths including this plan. No unresolved contract-conformance item in scope. remaining_validated_p1_p2: []. Live accuracy, actual billed usage, validation on new worlds and release readiness remain unmeasured. No automatic promotion. No provider run, host run, push or CI trigger was performed.
