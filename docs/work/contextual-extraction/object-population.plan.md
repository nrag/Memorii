# Direct object consolidation and field coverage

- Work ID: object-population
- Work type: implementation
- Delivery fidelity: Level 1, direct prototype on saved training observations and optional user-run live calls
- Status: complete
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: proposition-mapping.plan.md
- Related WorkPlans: referent-field-comparison.plan.md, referent-recovery.plan.md
- Canonical inputs: user-approved three interventions, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md, docs/design/statement_extraction_trial.md
- Expected outputs: direct class comparison, offline evidence, command and focused tests

## Objective, scope and completion contract

One bounded milestone on 27 training observations including two separate continuations. Keep the historical selected referents control, evidence repair, verification and strict scoring intact. Measure source-local object consolidation before population, explicit compatible relation questions, and a separate scalar pass independently and together. Do not train on labels. Exclude storage, cross-message identity commitments, other worlds, agent runs, validation/test sets, paid execution by the implementer, release and broad CI. No migration. Run the prior entry point for rollback. No production rollout.

## Design baseline, authority and change map

Head and base 76105bf7 on codex/extraction-recovery with inherited contextual, referent and proposition trial files, tracked and untracked. Preserve them, including existing design edits. No benchmark document changes. Prior selected control pinned by proposition_archive.REFERENCE_SHA256. Latest incremental mapping report 26b009dde63bcd0c340f80276d44b19f200fb56ae171021d0a0d5ce9fcc79416 includes a complete incremental arm and an incomplete source-only arm. Use only complete inputs for offline projections. No old reply is a new model decision.

## Requirements, production_entrypoint_bindings and validation matrix

Direct script -> experiment runner -> DirectDiagnostic.extract and existing authorized gateway -> registered prompts -> typed catalogue -> bind_pair -> unchanged live verification -> detached summarize. No storage caller. Confirm all original stages of the control against the archive. New catalogues preserve source positions. Keep metadata out of prompts. Unknown labels follow the supplied schema. Missing pages must block the affected arm. Preserve costs, checkpoints and shared decisions. Test unknown classes, ambiguous grouping, endpoint completeness, isolated fields, interrupted requests, retry accounting and exclusion. Check fingerprint stability, scoped typing, prompt contracts, identity hygiene, workflow scope and local replay. Limit two targeted corrections per demonstrated issue.

## Progress, decision and delegation ledger

The default available model is used for all roles. Read-only comparison_path_map checked the path and ledger. The prior combined trial already asked broad field questions. This comparison needs directed and explicit coverage. grouping_contract is the sole writer of the grouping contract, registration and contract tests. Coordinator owns disjoint trial files, evidence and documentation. Product controls remain unchanged. Early development excludes full CI, release and operational qualification.

## Evidence, review, blockers and outcomes

The first offline pass reproduced all control stages with frozen screening validated by load_inputs. 27 sources in every treatment. The nested proxy removed three occurrences. Supplemental field questions retained all 28 repaired matches and added 16 against 147 unmatched additional predictions. The independent scalar proxy used the complete earlier incremental predictions and scored four. First controlled run interrupted an HTTP send after a malformed reply, recovered nine earlier successes, completed the five arms and revalidated 177 dispatch receipts without repeating a success. No provider execution. See final verification below for final file fingerprints.

## Verification and review

Base 76105bf79805f07021a9c4d1a343d8e8cbb81820 plus local edits. Candidate implementation digest 3baac23c6e2a8a11678e96b123495a2f01de5c83847da5c99602a8fcdb26ccdd. The only new dispatch contract is mention_grouping:v1. discovery_session fingerprints its YAML and the direct sources. The production registration, conformance fixtures, grouping class, dispatcher, four object experiment modules, two test modules, launcher, identity path inventory, README and contextual design section are the change surface. No modification to the original selector, field or population prompt, evidence repair, verifier, graph queries, labels or scorer. No coordinate-derived protocol names. The delivery discussion uses P4-A only as an evidence reference.

The read-only targeted reviewer object_trial_review confirmed no P1/P2. Two confirmed P3 follow_up reporting observations led to the bounded evidence checks on shared retry accounting and missing archived operands. The first controlled ledger showed 158 combined dispatches without two earlier failed attempts shared with that treatment. Include consumers of the identical request and ordered typed claim digest on reporting copies only. The second issue concerned projected reference losses. Count those once per catalogue. Delta review found both issues addressed. Eight row owners disappear in the grouped projection, seven affect supplemental answers. The last two offline reports have equal complete arm and paired results.

Use the extraction-recovery checkout, shared Python 3.12.16, Ruff 0.17.6, Pyright 1.1.414. PYTHONPATH for development checks is memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps. The launcher sets its own path. The local proof is narrower than .github/workflows/pr-gates.yml, which includes Python 3.11 on the static path and separate unit shards. No CI changes or remote gates.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
files=("$bw"/object_*.py "$si"/mention_grouping.py "$ev"/test_{object_population,mention_grouping}.py "$bw"/discovery_session.py "$si"/{relationship_prompts,context_dispatch}.py memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/prompt_contract_manifest.py memorii/memorii/tools/identity_hygiene.py)
ruff check --no-cache "${files[@]}" memorii/tests/unit/core/test_prompt_contracts.py memorii/tests/unit/tools/test_identity_hygiene.py
pyright --pythonpath "$(which python)" "${files[@]}"
git diff --check
bash -n "$ev"/run_object_comparison.sh
bash "$ev"/run_object_comparison.sh
python -BP -W error /private/tmp/memorii-vineyard-replay/object-run-check.py
python -BP -W error -m pytest -p no:cacheprovider -q --tb=short "$ev"/test_{object_population,mention_grouping,proposition_mapping,referent_comparison,contextual_archive,contextual_population,schema_population,population_binding,participant_typing}.py
(cd memorii && python -BP -W error -m pytest tests/unit/core/test_prompt_contracts.py tests/unit/tools/test_identity_hygiene.py -p no:cacheprovider -q --tb=short -rs)
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
```

An initially incorrect synthetic evidence occurrence failed closed. Fixed the positive fixture and retained the negative. A concurrent fixture edit triggered the expected digest check, then the frozen suite passed. The broader extraction subset passed 89 tests, contract and identity tests passed 477 with three existing unstructured-input skips. After the two diagnostics the two changed feature suites passed 34 tests, with scoped static checks green. Final offline evidence /private/tmp/memorii-vineyard-replay/object-population-offline.ib2rnuux/comparison.json sha256 738c7f14a81ff6ec7e11e15cd5e790478e9c1305a60a225623d635962059fe86. The proxy results cannot measure actual model grouping or an independent scalar call. Live running is user-owned.

## Outcome and limits

Locally verified at the stated fidelity. Final controlled evidence /private/tmp/memorii-vineyard-replay/object-population-controlled.lwwsgo3x/comparison.json sha256 176945dc5e996a7f3130bd73ba53542a60e4d826c92170ba125c5562b26bc3b6. The harness substituted the HTTP boundary, interrupted one attempt and returned one malformed response. All 177 simulated sends accounted for, 175 successes reused, zero repeat dispatch on final restart. Combined cost includes 160 dispatches and preserves the unknown cost. The entire baseline stage data equals the historical referents stages. Scoped identity checks passed. Changed verifier batches in this harness get synthetic insufficient votes and establish no quality result. None of the earlier archive costs are new calls. The retained comparison control and diagnostic outputs remain distinct from production or release evidence.

remaining_validated_p1_p2: []

## Next action

None for local prototype implementation. Optional user-operated live evidence is separate.
