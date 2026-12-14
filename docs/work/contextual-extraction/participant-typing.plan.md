# Grounded participant discovery and contextual typing

- Work ID: participant-typing
- Work type: implementation
- Delivery fidelity: Level 1, bounded direct training prototype
- Status: complete for Level 1 local prototype
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: None
- Related WorkPlans: relationship-completion.plan.md, diagnostics.plan.md
- Canonical inputs: user-approved proposition discovery and schema typing proposal, docs/design/contextual_extraction.md and docs/design/prompt_contracts.md
- Expected outputs: registered direct-class experiments, offline report, user-run Luna launcher

## Objective and design baseline

Compare proposition-led mention discovery and supplied-schema classification independently and together. Preserve the historical discovery comparator. Use one frozen occurrence set per upstream arm. Withhold reviewed instance data, predictions from other experiments and business-specific grammar. The supervised schema contains only class and field definitions. Exclude relationship prediction, actual qualification, storage, agents, other worlds and external calls by the implementer.

## Scope, identity, entrypoints and ownership

Extraction recovery 7c21940a3b7c4a6ee9b389b8303d9553e01671c6. Existing uncommitted completion, semantics, statement, prompt and identity files are inherited. Preserve those changes and the other working tree. New names describe behavior only. No production caller, store, migration, event or authority change. Opt-in evaluator uses DirectDiagnostic.extract, Session.client, ReviewClient, registered relationship prompts, Gateway and source validation. Previous E0 goes through diagnostic_archive.load and syntax_comparison._baseline. Prompt registration needs runtime, conformance, YAML, output models and digest. Schema digest 2c6679a66bc9e3ab01e33129e9a44c21bfbbb9d8682ef400b5abe803dd9448f1. Scorer digest 55f741710bfa94c60cf2f440012537ab388880a62ad7064e6a3f66bb85efcf76. No scoring edits or new hygiene exceptions. Rollback by leaving the new launcher unused. CI and release certification deferred.

## Single milestone and validation matrix

- Discovery alone takes the source, groups nested literal participants under propositions and emits open provisional types. Check nonliteral, repeated, overlapping and out-of-frame spans.
- Typing takes only fixed spans, original source and generic schema data. Validate complete, unique decisions, unknowns and evidence. Keep abstentions explicit. Compare on both the archived baseline and identical discovery output.
- Freeze the full opening and both endings. Compare the 27 messages with strict scores and paired changes. Report incomplete outputs, actual calls and input identities. Offline proxies cannot establish live quality.
- Run targeted unit, prompt contract and identity checks, controlled wire path and direct offline command. Use private archives. No paid calls. Include a targeted review.

## Progress, delegation and risks

Terra read-only mapper identified the source validation, prompt, digest and archive boundaries. Spark was unavailable. A Terra worker owned the two prompt registrations, their runtime and conformance wiring and tests. The coordinator owned binders, replay, command, offline proxy, documentation and integration tests. The submitted worker slice was handed back before coordinator refinements. No historical digest was updated.

## Evidence and decision log

The initial full offline replay reproduced the retained spans and scores. The discovery proxy groups archived bound relationship participants plus repeated standalone occurrences. The typing proxy selects only a unique prior type or unambiguous directed schema signature. Proxies share historical proposals and cannot establish live quality. The supervised typing step deliberately receives no old class decisions. Combined reuses the very same discovery reply with its grounded roles. The strict scorer and schema remain untouched.

Full transport rehearsal using 96 simulated replies from archived controls reproduced all four views, pairwise changes and coverage. The initial regression suite passed 544 tests with three pre-existing structured fixture skips. No paid calls, hosted jobs or other worlds.

## Review log

Targeted independent Terra review found no material defect. One P3 follow_up, contract clarity. The prompt now describes the existing 64 distinct occurrence catalogue limit. A regression covers exactly 64 and overflow. The coordinator also replaced Python 3.12-only batching with slicing for Python 3.11 support.

## Completion evidence and limitations

Base 7c21940a on codex/extraction-recovery with inherited changes. Final trial implementation digest c44608e6829c45f473bc80039da16335172cbf68d87be3e18569bb50b44b4191. The scorer, precision implementation and schema have no diff. Python 3.12.16 shared environment. No release, production, CI or external quality claim.

The coordinator checked both prompt registrations, occurrence and speaker-independent source binding, catalogue limit, duplicate/missing decision rejection, distinct nested candidates, disputed types, stale input, independent and combined input isolation, controlled dispatch and partial reporting. The independent targeted review and bounded follow-up are closed. remaining_validated_p1_p2: []

- Offline report /private/tmp/memorii-vineyard-replay/participant-typing-offline.gcp6m39b/comparison.json. All 27 messages, zero dispatches. Retained 149 exact spans and 68 typed, discovery proxy 133 and 36, typing proxy 149 and 74, combined proxy 133 and 74. Both endpoints typed on 15, 6, 18 and 18 of 146 rows respectively. No new relationship measurements.
- Full controlled replay /private/tmp/memorii-vineyard-replay/participant-typing-controlled.5ib2wykg/comparison.json. Simulated OpenRouter responses from the archived proxy decisions at the HTTP boundary. All 96 dispatches recorded. Per-arm, pairwise, common results, input and implementation identities equal the offline report. Independent typing recovered eight and lost two reviewed typed spans. Do not promote from proxy scores.
- Final Ruff, scoped Pyright, identity hygiene, launcher syntax, diff whitespace and schema/scorer preservation checks passed. Final focused suite 545 passed, three unrelated prompts without structured input skipped. No modules under host integrations or storage exercised. No hidden split or credentials used.

## Verification commands

From the extraction checkout with the shared virtual environment on PATH:

```sh
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
export PYTHONPATH="$PWD/memorii:$PWD/$ev"
python -B -P -W error -m pytest -p no:cacheprovider -q --tb=short "$ev/test_participant_typing.py" "$ev/test_relationship_completion.py" "$ev/test_schema_population.py" "$ev"/test_population_{pair,binding,verification,semantics,evidence,replay}.py memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py -rs
ruff check --no-cache --output-format concise "$si/participant_typing.py" "$bw/participant_comparison.py" "$bw/participant_archive.py" "$ev/test_participant_typing.py" "$si/relationship_prompts.py" "$si/context_dispatch.py" "$bw/discovery_session.py" memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/{prompt_contract_manifest,unit/core/test_prompt_contracts}.py && pyright --pythonpath "$(which python)" "$si/participant_typing.py" "$bw/participant_comparison.py" "$bw/participant_archive.py" "$ev/test_participant_typing.py" "$si/relationship_prompts.py" "$si/context_dispatch.py" "$bw/discovery_session.py" memorii/memorii/core/prompts/runtime_manifest.py && python -B -P -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json && git diff --check
bash evals/source_extraction/run_participant_typing.sh
```

## Next action

None for this prototype. The user owns the live Luna measurement described in evals/source_extraction/README.md.
