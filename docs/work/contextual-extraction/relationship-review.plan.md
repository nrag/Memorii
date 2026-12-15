# Entity pairs and independent relationship review

- Work ID: relationship-review
- Work type: implementation
- Delivery fidelity: Level 1, direct training prototype with offline evidence first
- Status: complete for the offline and controlled prototype
- Coordinator: main thread
- Created: 2026-12-14
- Last updated: 2026-12-14
- Parent WorkPlan: occurrence-population.plan.md
- Related WorkPlans: object-population.plan.md
- Canonical inputs: user-approved separate interventions, docs/design/contextual_extraction.md, docs/design/prompt_contracts.md and docs/design/statement_extraction_trial.md
- Expected outputs: direct class comparison, saved replay, held-out screening diagnostics, opt-in command and focused checks

## Objective, scope and completion contract

One bounded implementation milestone. Reproduce A+C as baseline and P4-A as control on all 27 training messages including independent continuations. Separately measure directed reference questions between distinct provisional objects, split the identical baseline claims into smaller and individual verifier requests, and give the full baseline batch its declared types and directed reference signature. No custom domain definitions, benchmark labels or language rules in proposals. Keep strict grader, original prompt, precise citations, binder, independent review and source permissions. No storage, agent paths, other worlds, held-out evaluation, paid inference, release or production approval. No migration. Rollback by omitting the opt-in comparison. Required evidence includes request validation, original control parity, completion on saved observations, exclusion of changed verifier batches without new answers, controlled recovery and targeted review.

## Design baseline and change map

Branch codex/extraction-recovery at 76105bf79805f07021a9c4d1a343d8e8cbb81820 with inherited tracked and untracked experiments. Preserve the separate main checkout and user edits. Use occurrence-population-live.lhxeltxw/comparison.json SHA256 599ff863f3c2169e450243ec35f02db6c3b1d3953eedb0a39ef5ed8fc1860d87, journal SHA256 03b6c2e5f6df507bb18e549f0c176ab2fdcedffae15c6d30a017bb600bf8eb1f and earlier pinned ancestors. Full source, prompt and registration checks precede dispatch. Changes to direct experiment code, registered verifier prompt, manifest, tests, identity inventory and docs only. No default runtime behavior, committed state or prior stored contract changes. Behavioral identities describe actual treatments and protocol fields.

## Requirements, gates and production_entrypoint_bindings

| Requirement | Implementation | Tests | Evidence | Status |
| --- | --- | --- | --- | --- |
| Eligible object pairs with literal witness | object_pairs | duplicates, sibling sources, disjoint witnesses | filtered archive vs baseline | verified |
| Independent review sizes | review_pages | duplicate, missing, shifted, exact source | prompt counts and controlled screen | verified |
| Typed review | schema_verification:v1 | prompt registration and strict replies | schema coverage and controlled review | verified |
| Direct comparison | run_object_comparison.sh and relationship_review | pins, recovery, costs | 27 messages and branches | verified |

DirectDiagnostic.extract or bind via Trial.request with original Session and Gateway control, exact per-page ordered claim signatures, complete reassembly on the parent Discovery and detached contextual_scores.summarize. No adapter or storage caller. Scoped Python 3.12, Ruff, Pyright, schema, prompt and identity gates plus controlled simulations. .github/workflows/pr-gates.yml includes Python 3.11 and broader jobs outside this level. No remote gates. No launch with an altered registered input. Defer provider efficacy to subsequent opt-in trial.

## Delegation, progress and decisions

Default available model for all roles. Read-only review_preflight mapped digest checks and source routing. typed_review_contract owns only the new registered prompt, registration, dispatch and contract tests. Coordinator owns disjoint evaluation code and evidence. One targeted reviewer after freeze. Repeated references in the prior run produced many unmatched predictions. Saved A+C has 75 bound claims in 22 nonempty messages. Separate all changes. Provisional alias links must never move claim endpoints or turn an alias into evidence. No prior verdict on a changed request. Historical batch disagreement is observational.

## Candidate freeze and local evidence

Frozen Level 1 direct trial implementation digest
`5e88b3295c29b7745253290b6e3a201266f7d4a9f1520713d9d18f85f36beb8e`
from discovery_session.implementation_digest at the branch head above. This
includes the complete inherited local extraction sources, eval Python and
prompt assets. The changes for this milestone are object_pairs, review_pages,
relationship_review, review_archive, test_relationship_review, object_comparison,
occurrence_population, situation_comparison, discovery_session, identity_hygiene,
context_dispatch, context_prompts, schema_verification:v1, runtime_manifest,
prompt_contract_manifest, test_prompt_contracts, the extraction README and
contextual_extraction.md. No movement during review. No known failed focused
gate. Scoped Ruff, Pyright, identity scan, git diff --check passed. 128
extraction and 484 identity and prompt checks passed with 3 existing skips.
The full prompt test module outside the normal type scope retains 18 prior
Pyright diagnostics on unrelated lines per the prompt author.

Local evidence under /private/tmp/memorii-vineyard-replay

- relationship-review-offline.bej1l2wk/comparison.json SHA256 a55ccac8ecafdab5c984ec6eb227a217a0206bc3a1da7abf418884fd891ff51c. No dispatches. Exact parity on the three frozen histories and all A+C verifier inputs. Pair screening pending provider evidence.
- relationship-review-controlled.om4apt9b/comparison.json SHA256 fe053cc9aefe4069bd137ab18aeac90f27ec5a9482881d2ca565f133c330be2c. review-run-check.py intercepted HTTP using only saved fields and synthetic abstentions. One forced malformed reply and one interrupted attempt. All 160 successful calls reused on final restart. No network or quality inference.

## Evidence and interpretation

The [direct comparison](../../../evals/source_extraction/README.md#independent-relationship-review)
reproduced the complete pre-existing A+C, P4-A and constrained supplemental
stage scores. Replaying the earlier --preserve-mentions mode also reproduced
all cases, scores and prompt contracts from occurrence-population-offline.q15jrlr2.
The strict scorer, schema, reviewed labels and original verifier are unchanged.

| Before verifier | Matches / predictions | Precision | Recall of 146 | Exact citations | Graph answers |
| --- | ---: | ---: | ---: | ---: | ---: |
| P4-A control | 28 / 79 | 35.4% | 19.2% | 13 | 5 |
| A+C baseline | 29 / 75 | 38.7% | 19.9% | 12 | 7 |
| Previous constrained A+B+C | 44 / 195 | 22.6% | 30.1% | 18 | 8 |
| Entity pair replay | 39 / 140 | 27.9% | 26.7% | 15 | 8 |

All rows use 312 proposed mentions, with 138 exact spans and 126 exact typed
spans of 184. Only 16 of 26 questions have unique starts. The pair replay
keeps all baseline predictions and all scalar values. It recovers the current
revision answer. Of 437 eligible triples, 48 were self-pairs, 26 already
bound through another occurrence and 42 redundant. Of the remaining 321,
93 require an alias witness. Compared with the prior supplement, the five
lost matches involve B-23 versus E-42 booking twice and staged versus
staging three times. Group equivalence cannot substitute for exact source
evidence. All 11 expected edges on the signed release still lack at least
one exact endpoint. This limits all three treatments.

Frozen A+C declines to 26 of 53 relationships after screening. Two strict
losses belong to the six-claim original booking source, one to the three-claim
replacement source. Three-claim pages change 51 of 75 reviews in 21 requests.
Singleton pages change 70 in 70 requests. Typed review changes all 75 in 22
requests. Four pages are identical across size treatments. With 37 field
pages, a complete live run plans 146 distinct requests before changed
supplemental verification and retries. The offline projection changes 14
supplemental review batches. No quality scores on changed verifier requests.
Keep A+C as the reference.

## Reproduction and closure

Use the shared Python and paths in occurrence-population.plan.md. Run
the following from the extraction checkout.

```bash
ev=evals/source_extraction
bw=$ev/belief_worlds
si=memorii/memorii/core/semantic_ingestion
files=("$bw"/{object_pairs,review_pages,review_archive,relationship_review,occurrence_population,object_comparison,situation_comparison,discovery_session}.py "$ev"/test_relationship_review.py memorii/memorii/tools/identity_hygiene.py "$si"/{context_prompts,context_dispatch}.py memorii/memorii/core/prompts/runtime_manifest.py memorii/tests/prompt_contract_manifest.py)
ruff check --no-cache "${files[@]}" memorii/tests/unit/core/test_prompt_contracts.py
pyright --pythonpath "$(which python)" "${files[@]}"
python -BP -W error -m pytest -p no:cacheprovider --tb=short -q "$ev"/test_{relationship_review,context_review,object_population,occurrence_population,mention_grouping,contextual_population,proposition_fields,referent_comparison,schema_population,population_binding,population_evidence,population_verification,population_pair}.py
python -BP -m memorii.tools.identity_hygiene --root . --allowlist .agents/identity_hygiene_allowlist.json
(cd memorii && python -BP -W error -m pytest tests/unit/tools/test_identity_hygiene.py tests/unit/core/test_prompt_contracts.py -p no:cacheprovider -q --tb=short)
git diff --check
bash -n "$ev"/run_object_comparison.sh
bash "$ev"/run_object_comparison.sh --relationship-review
python -BP /private/tmp/memorii-vineyard-replay/review-run-check.py
bash "$ev"/run_object_comparison.sh --preserve-mentions
```

Targeted independent_review on the frozen candidate reported no material
issues. The reviewer reconstructed 321 pair choices, all 75 directed
definitions and all 91 size-treatment pages. The coordinator checked all
three historical projections, the unchanged ordered member IDs, per-source
evidence and scalar equality, observed field losses, forced failures and
complete checkpoint reuse. The controls establish routing only. Live efficacy,
other worlds, production integration and remote gates remain outside scope.

remaining_validated_p1_p2: []

## Next action

None for the offline prototype. Fresh provider judgments are optional and
require a separate operator invocation.
