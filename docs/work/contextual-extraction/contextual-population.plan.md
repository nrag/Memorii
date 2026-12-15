# Contextual mentions through schema population

- Work ID: contextual-population
- Work type: implementation
- Delivery fidelity: Level 1, direct training prototype
- Status: complete for Level 1 local prototype
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: participant-typing.plan.md
- Related WorkPlans: population-evidence.plan.md
- Canonical inputs: user-approved three experiments, docs/design/contextual_extraction.md
- Expected outputs: frozen baseline, offline comparison and direct Luna launcher

## Objective, completion contract and scope

Retain historical discovery plus contextual typing for 25 opening messages and two independent endings. Isolate additive source-bound alternatives, candidate rejection, and downstream schema population with deterministic citation repair. Preserve and push the baseline separately. Finish when strict replay, a controlled provider rehearsal and focused checks establish a runnable local experiment and the live command is documented. No live model calls by implementer, agent harness, storage, other world, production change, calibration, CI or release claim.

## Design baseline, sources of truth and constraints

Base codex/extraction-recovery 7c21940a. Preserve inherited completion, semantics, statement and identity changes and the separate durable-delivery checkout. AGENTS.md, .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md, docs/design/{memorii_spec,prompt_contracts,contextual_extraction,latent_graph_simulator}.md. Keep supervised schema, strict scorers and validators fixed. Use no label lists, grammar, case-specific conditions, reviewed instance inputs or reused verification for changed claims. Keep reports private. All outcomes are provisional.

## Requirement coverage ledger, change map and verification matrix

- Check archived source, configuration, exact occurrence positions, input receipts and strict baseline. Test stale and incomplete inputs. Historical display names stay in evidence only.
- Compare alternate spans and filtering separately and jointly. Test nested and repeated mentions, conflicts and missing types. Preserve baseline, ordered identity and citations.
- Direct diagnostic to schema population, literal evidence repair, original binder and independent screening. Exercise shifted indices, attribution, exclusions, counterfactual branches, stage costs, controlled full transport and offline zero-dispatch safety. No gate or scorer changes.

## Migration, rollout and rollback

No public or persisted change. Invoke the isolated script explicitly or return to the existing runner. Higher-level CI, hardening, transfer and release gates are deferred. Unverified proposals cannot become committed memory.

## Progress, decision and delegation log

One bounded milestone. Coordinator owns git selection, experiments, commands and integration. Independent read-only binding mapper checks population and scoring boundaries. One worker owns only contextual_archive and its focused tests, so the coordinator can stage only the approved comparison. Default agent model, no paid evals. Reject partial archives. Historical experiment implementation includes unrelated exploratory code and stays pinned as produced.

## Evidence, review and blockers

The original session can replay the baseline with the contextual_archive module and retained private receipts. No blockers for local prototype verification. Fresh model quality remains a separate user measurement.

## Review log

Focused read-only reviewer found P2, changes_required, experimental correctness. Confirmed that 35 nonempty verifier requests in the full transport rehearsal contained duplicate batches for a given source. Share an answer only for identical bound claims with the same ordered operand types and observation. Reapply the answer on each original graph. No reuse across sources. No other material review findings.

Baseline reproduced and pushed. Independent replay and controlled dispatch are under verification.

Confirmed fixed. Source-local screening reuses only identical verifier observations, full ordered claim records and operand types. Reapply the typed vote to each graph. The bounded reviewer independently reproduced 16 nonempty verifier inputs, including refusal of sharing across altered claims. Both success and malformed-response regressions passed. No unresolved P1/P2 findings.

## Comparison evidence

Training-only archive probes measure conditional transfer of earlier proposals. All 27 original population replies are available despite incomplete historical independent screening. Withhold every historical verifier vote. The four predicted inputs form 56 distinct per-message batches. Baseline and filtered agree on 131 typed matches and 73 covered endpoint pairs. Corroborated alternatives gain three typed matches and four pairs. The combined arm removes 58 baseline occurrences including six untyped true mentions and adds 37 with four exact matches. Complete 27-message offline run, no provider calls. Original and repaired link matches were 19 to 34 and 20 to 35. The first focused controlled tests passed, including malformed verifier exclusion.

## Baseline evidence and decisions

Verified isolated index tree e63503a9a537b6c1e54e371d2742b97d015683bc using shared Python 3.12.16, contextual_archive CLI, pytest with -W error for participant typing, contextual archive, schema population and test_prompt_contracts, scoped Ruff and identity hygiene. 290 passed, 3 pre-existing structured-input skips. Remote matched 76105bf79805f07021a9c4d1a343d8e8cbb81820. Baseline 149 exact and 131 typed for 184 reviewed mentions, 73/146 typed endpoint pairs. The archive worker reproduced both views. The mapper identified field ownership by local index as unsafe across catalogues. Reindex for scoring only.

Exploratory selection on saved training outputs found that accepting all extra typed spans yields 139 matches in 486 proposals. Requiring both earlier flat and grouped predictions to agree on offsets yields 134 in 387. Filtering untyped mentions alone keeps 131 in 300. Unsupported enclosing phrases were tested separately from additive alternatives. These are training choices, with no transfer claim.

## Verification commands and outcome

Shared Python 3.12.16 from the extraction checkout with the repository and source_extraction import roots. Files are local on the baseline commit. The design, data order, binding, prompt and scoring contracts are unchanged. Only the evaluation runner and offline transforms use these new inputs.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
export PYTHONPATH="$PWD/memorii:$PWD/$ev"
bash -n "$ev/run_contextual_population.sh"
bash "$ev/run_contextual_population.sh"
python -B -P -W error -m pytest -p no:cacheprovider -q --tb=short $ev/test_contextual_{population,archive}.py $ev/test_participant_typing.py $ev/test_schema_population.py $ev/test_population_{binding,pair,evidence,replay}.py -rs
ruff check --no-cache $bw/contextual_{population,projection,scores,mentions,archive}.py $ev/test_contextual_{archive,population}.py
pyright --pythonpath "$(which python)" $bw/contextual_{population,projection,scores,mentions,archive}.py
python -B -P -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
git diff --check
```

All exited zero. 44 tests passed. Local implementation digest 5553d00732e6d83648d075f6e365aa5e580351362b528eb3a5310adc948ddcf9. Evidence under /private/tmp/memorii-vineyard-replay:

- contextual-population-offline.mri3xd58/comparison.json, SHA256 2bfc04dfd410985fb87f297a2f590ecf73e74aa98bbbcc8fd319432f65764c55. Zero calls. Independently recomputed span, type and endpoint counts. All graphs show 25 opening sources and two independent 26-source endings.
- contextual-population-controlled.k1nz6b4z/comparison.json, SHA256 99071bf75373e59cd8ee07442d2dcda8ffb2956b1d8658e31e5947bace31c617. Simulated OpenRouter by passing an opener to contextual_population.run. Return each archived projected reply by population input digest and insufficient decisions for all verifier rows. All four original and repaired reports equal the complete offline reports. All screened arms have zero surviving links. 56 distinct population and 16 verification calls simulated, with per-arm cost checks. Zero paid calls.

## Limits and retrospective

The corroborated spans cost extra upstream predictions outside the current call totals. Filtering improves precision but loses six exact untyped occurrences. Property matches after repair are 10/90 and correct answers remain 11/26. Only two or five of twelve clearance checks were measurable. Fresh population quality cannot be inferred from replay. Keep the baseline frozen.

## Next action

None for the local prototype. The documented optional live command is for the user's direct Luna measurement.
