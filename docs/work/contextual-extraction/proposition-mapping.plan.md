# Direct proposition mapping with prior entity candidates

- Work ID: proposition-mapping
- Work type: implementation
- Delivery fidelity: Level 1, bounded offline learning loop and an opt-in direct class runner
- Status: complete
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: referent-recovery.plan.md
- Related WorkPlans: participant-typing.plan.md, referent-field-comparison.plan.md
- Canonical inputs: approved four-stage prototype, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md
- Expected outputs: opt-in mapping class, comparison runner, focused tests, archive evidence and command

## Objective

Test proposition coverage and proposed identity links on a scoped growing graph. Use the actual classifier inputs, source validation and strict scorer. Never supply reviewed mentions, properties, answers or future branch data to the extractor. No paid execution by the implementer.

## Completion contract and scope

One bounded milestone. Verify a frozen 27-source comparison, source-first proposition receipts, explicit disposition coverage, verification isolation, and opening plus two independent continuations. Compare mapping with and without earlier candidates on identical inputs. Run offline, then controlled provider responses through the same direct entrypoint, including failure and restart. Evidence at local prototype level only. No storage, host integration, cross-world generalization, CI or release approval. Avoid changes to prior prompts, validators and metrics. No migration. Roll back by using the original runner. Prior evidence is diagnostic only.

## Baseline, sources of truth and change impact

codex/extraction-recovery 76105bf7 plus inherited experiment edits and new files. Keep unrelated worktrees and design edits intact. Pinned reference comparison 21e5d2dc73144de44be707cd30d5047cc29c3e6cbaafa1b6da14bf002b50967a. Read AGENTS.md, .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md, docs/design/{memorii_spec,contextual_extraction,latent_graph_simulator,statement_extraction_trial,prompt_contracts}.md and docs/development/static_tooling.md. Preserve candidate separation, egress, interval evidence and strict parsing.

## Identity, authority and production_entrypoint_bindings

Behavior names describe mapping propositions and prior occurrences. No planning coordinates, persisted records or production integration. Direct CLI -> DirectDiagnostic -> registered relationship contract -> SchemaPopulation and bind_pair -> original independent verification -> diagnostic Prefix.predicted and strict graph and scalar reports. Prior data enters the mapping request only with source permits. Historical receipts never authorize changed facts. One new prompt plus manifest, registration fixture, implementation fingerprint and dispatch. Reference scoring is isolated. Keep the inherited retry ceiling and separate original, repaired and screened denominators.

## Validation and gate ledger

Focused Python 3.12 checks with warnings as errors, prompt registry, invalid bookkeeping, source and prefix controls, branch isolation, unknown labels, saved replay, controlled live transport, interruption recovery, scoped Ruff, Pyright, identity hygiene and diff checks. The GitHub PR workflow runs Python 3.11 static analysis and unit shards. Full platform suites and operational provider evidence are deferred to later levels. No existing direct experiment CI coverage assumed.

## Progress, decisions and delegation

Coordinator owns orchestration, scope checks, offline evaluation and docs. Default available model for all roles. Read-only proposition_path_map mapped source binding, archived receipts and history. mapping_contract is the sole writer for isolated prompt registration and conformance files. Use targeted frozen review. No broader gate request.

## Implementation, results and decisions

The direct launcher run_proposition_comparison.sh invokes proposition_comparison.run. The pinned earlier trial is re-bound against its original selected or retained catalogues. verify decisions are projected only for the matching saved claims. All four comparator scores reproduced. The new archive reader obtains 100 proposition groups from 27 frozen discovery results with 11 invalid participant receipts excluded, preserving all groups. Live mapping cannot access the saved field replies through the Inputs object. The current prompt and source-only binder account for each group. Prefix.query and graph.lookup provide scoped earlier candidates, with permits rechecked by DirectDiagnostic.extract. Only the current source is available to the independent verifier. The two history forks never see one another. No authoritative identities are created.

The offline projection assigns unchanged earlier field proposals to propositions and applies standard binding. One correction links a scalar by a literal in its proposition even if the cited owner occurs earlier. The final proof must include both. A second correction repairs an occurrence only when the original evidence contains a unique eligible value. This recovered two revision numbers while excluding three ordered ranks accidentally bound to digits inside unrelated counts. Changing the current catalogue through prior evidence is part of the treatment on four messages. No improvement in relationship quality was demonstrated by the offline projection. The model must generate new fields to test the prompt.

## Verification, review and evidence limits

Base and head 76105bf7 with the inherited dirty experiment tree and the additions. Implementation digest deaf49eb3c7a021b575d305181a8262179e3d86c033a8e9a02982002af9df720. Tools at the extraction checkout used shared Python 3.12.16, Ruff 0.17.6, Pyright 1.1.414. The test commands used PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps. All recorded final commands exited zero.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
files=("$bw"/proposition_*.py "$si"/proposition_mapping.py "$bw"/referent_comparison.py "$ev"/test_proposition_mapping.py "$bw"/discovery_session.py "$si"/{relationship_prompts,context_dispatch}.py memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/prompt_contract_manifest.py)
python -BP -W error -m pytest -p no:cacheprovider -q --tb=short "$ev"/test_{proposition_mapping,referent_comparison,contextual_archive,contextual_population,schema_population,population_binding,participant_typing}.py
(cd memorii && python -BP -W error -m pytest tests/unit/core/test_prompt_contracts.py -p no:cacheprovider -q --tb=short -rs)
ruff check --no-cache "${files[@]}" memorii/tests/unit/core/test_prompt_contracts.py
pyright --pythonpath "$(which python)" "${files[@]}"
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
bash -n "$ev"/run_proposition_comparison.sh
git diff --check
bash "$ev"/run_proposition_comparison.sh
python -BP -W error /private/tmp/memorii-vineyard-replay/identity-control.6P49np0O/controlled.py
```

56 focused tests and 295 prompt tests passed. Three existing unstructured prompt tests skipped. Explicit Pyright on the prompt unit test file separately reproduced 18 pre-existing errors with or without the change. No full repository or GitHub gate claim.

Evidence under /private/tmp/memorii-vineyard-replay. Offline proposition-mapping-offline.ucb0pumo/comparison.json SHA256 4fba43b70da448b180897097582875c33d9b937ed5ea95d361610401a649e5d3. Both treatments bound at least one output on 60 groups, abstained on 39 and rejected all outputs for one. Source-only and incremental had respectively 129 and 130 typed, 28 correct links each and eight correct values each. Graph questions had 16 available and five correct on each arm. The missing ten prevent an aggregate graph accuracy claim. The incremental arm proposed four identity links. No live dispatch.

Controlled proposition-mapping-controlled.eh5j6rkg/comparison.json used synthetic responses for transport only. One malformed mapping and an interrupt both recovered on their second attempt. A subsequent replay reused 79 dispatched successes with no new sends. The injected insufficient decisions retained zero screened links. The default-model mapping_review inspected both reports, 1,225 earlier candidates per report and the frozen path. No confirmed Level 1 product defects. Accepted clarification that earlier evidence can affect the catalogue and mapping together. Earlier learning controls remain unchanged. Fresh live mapping, authoritative identity resolution, deployment and hardening remain outside this locally verified prototype.

remaining_validated_p1_p2: []

## Next action

None for the offline implementation. The documented optional live comparison is user-operated.
