# Referent selection and field coverage

- Work ID: referent-field-comparison
- Work type: implementation
- Delivery fidelity: Level 1, direct experiment with replaceable local archives
- Status: complete
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: contextual-population.plan.md
- Related WorkPlans: participant-typing.plan.md, population-evidence.plan.md
- Canonical inputs: approved span selection and explicit field decision experiments, docs/design/contextual_extraction.md
- Expected outputs: four paired arms, direct launcher, deterministic local comparison and focused checks

## Objective, design baseline and completion contract

Use all 27 training sources, their archived predicted spans and the frozen contextual baseline on codex/extraction-recovery at 76105bf7. Compare occurrence selection, per-owner field decisions and both together. Measure source-bound typed mentions, endpoint availability, links, citations, scalars and provisional answers with the existing scorer. Require zero provider calls for offline proxies and verify live wiring with simulated transport. Deliver the direct live command. No live dispatch by the implementer, agent, storage, other world, CI or release activity.

## Sources of truth, constraints and scope

AGENTS.md, .agents/PLANS.md, docs/design/{memorii_spec,prompt_contracts,latent_graph_simulator,contextual_extraction}.md, docs/IMPLEMENTATION_RULES.md and the contextual population plan govern this trial. Only source-bound candidates and the supplied schema may enter decisions. Keep reviewed instances, answers, expected graph, language rules and domain-specific vocabulary out. No automatic qualification or commits to memory.

## Requirement coverage ledger and change map

One bounded milestone. Evaluation scripts own source archive checks, paired execution, reporting and projection. Registered semantic ingestion contracts own structured replies, selection and schema field validation. Use the existing DirectDiagnostic client, SchemaPopulation, bind_pair and source-local verifier. No production entrypoint is added. Retain existing changes including the local population, completion, prompt registration and identity work. Separate durable-delivery checkout is excluded. Prompt IDs name behavior. No planning names in code, schema or artifacts. Only additive prompt and trial interfaces. Rollback by using the earlier launcher.

## Progress, decision and delegation log

Coordinator is sole writer. Default read-only preflight mapper traces scoring, prompts, verification and accounting. One bounded prototype with offline proxies first, then a controlled rehearsal. Deferred work includes independent live quality, generalization and production gates.

## Verification commands, review and evidence

Run the offline launcher, controlled OpenRouter substitute, focused pytest with warnings as errors, prompt contracts, scoped static checks and diff review. Record exclusions and failed pages. No inferred quality on missing calls.

## Blockers and limits

Historical predictions cannot supply a fresh model decision. Record the diagnostic proxy separately from actual live results.

The read-only mapper confirmed that field indices must be recompiled per catalogue, verifier sharing requires exact source-local claims, and accounting needs the two added stages. Baseline replay reproduced 149 exact and 131 typed occurrences, 73 typed pairs. The first support-ranked proxy lost 16 correct types and gained six. Repeated surface expansions were displacing valid anchors. Test incumbent-first competition without a grammatical rule. The new registered prompts passed the existing prompt suite (288 passed, 3 skips).

Initial offline replay reproduced the entire baseline before and after binding. The incumbent-first proxy yielded 135 typed mentions and 77 typed pairs. Field pooling recovered four additional correct links, five with selection, at a precision cost. Added co-referent mentions made four graph questions unmeasurable. Full simulated transport reproduced all four offline original and repaired scores. The 183 synthetic dispatches included 27 selectors, 49 populations, 72 field pages and 35 verifier requests. All simulated votes were insufficient.

## Verification and outcome

At local base 76105bf7 with inherited edits preserved, the final offline implementation digest was 26f02f43669f78bfd60bd895d5c2c5b8cf0ee0665e44e80186a2484bd88d621e. Python 3.12.16, Ruff 0.17.6, Pyright 1.1.414 in the shared environment. From the extraction worktree with memorii and evals/source_extraction on PYTHONPATH, these checks exited zero.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
bash -n $ev/run_referent_comparison.sh
bash $ev/run_referent_comparison.sh
python -BP -W error -m pytest -p no:cacheprovider -q --tb=short $ev/test_referent_comparison.py $ev/test_contextual_{population,archive}.py $ev/test_participant_typing.py $ev/test_schema_population.py $ev/test_population_{binding,pair,evidence,replay}.py -rs
(cd memorii && python -BP -W error -m pytest -p no:cacheprovider -q --tb=short tests/unit/core/test_prompt_contracts.py -rs)
files=($bw/referent_{comparison,archive}.py $bw/contextual_scores.py $si/{referent_fields,relationship_prompts,context_dispatch}.py $bw/discovery_session.py memorii/memorii/core/prompts/runtime_manifest.py)
ruff check --no-cache "${files[@]}" $ev/test_referent_comparison.py memorii/tests/prompt_contract_manifest.py memorii/tests/unit/core/test_prompt_contracts.py
pyright --pythonpath "$(which python)" "${files[@]}"
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

52 focused cases passed, then 288 prompt contract checks passed with 3 existing structured-input skips. Independent read-only review confirmed pairing and costs. P3 follow_up diagnostics finding confirmed and addressed in the display for partial reports with no property targets. The new suite passed 9/9 including the added partial-display regression. Replayed the final candidate and checked identical full report contents except the implementation fingerprint. The three strict scoring, binding and provisional graph modules were unchanged.

Under /private/tmp/memorii-vineyard-replay the final referent-fields-offline.18_86a_d/comparison.json (SHA256 fa6f1a7e350b281f4bd20461b90c8d55ec1463c677d58b191dc87be3b886789d) and pre-display-change referent-fields-controlled.6plqu_ra/comparison.json (SHA256 ba5daeaa749068ee1b990d3e405cf3ad00cd6ae3f5bccdece4ca7fe72e963739) cover all 27 sources. Controlled run used an injected opener with saved reply lookup by exact input digest and insufficient verifier responses. Original and repaired results were identical across modes. No real requests. Graph answers after repair were 7, 5, 7 and 5 in baseline, selection, fields and combined order. Respective link matches were 28/74, 28/74, 32/93 and 33/97 proposed against 146 expected. No promotion. No production or release acceptance.

remaining_validated_p1_p2: []

## Next action

None for local implementation. The optional user-run live comparison is documented in evals/source_extraction/README.md.
