# Direct semantic qualification and normalization

- Work ID: direct-meaning-design
- Work type: design
- Delivery fidelity: Level 1, replaceable read-only direct class experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-11
- Last updated: 2026-12-11
- Parent WorkPlan: [Reconstruction design](../vineyard-reconstruction/design.plan.md)
- Related WorkPlans: [Implementation](../vineyard-reconstruction/implementation.plan.md), [Conversation qualification](../belief-world-evals/conversation-qualification.design.plan.md)
- Canonical inputs: current extraction-recovery workspace, direct report pair, source contracts below, user scope
- Expected outputs: [Direct semantic qualification](../../design/direct_semantic_qualification.md) and this record

## Objective and problem definition

Help the person evaluating the extractor distinguish uncaptured arguments, different words for the same meaning, unsupported assertions and ineligible effects. Both producers leave all their bound relationships unverified in the saved run. Design a general way to evaluate meaning while preserving exactly what qualifies today and making clear which additional evidence can qualify a claim. One design milestone. No model or production changes here.

## Scope, constraints and invariants

Only the existing source-message class under an empty scoped prior. No vocabulary or grammar additions, no host-specific logic, no fixture hints, no weakening strict scoring or admission, no persistence, dispatch, agent, other world or held-out runs. Inherited proof paths remain in the control. Later deployment, release, storage and broad hardening are excluded. No deviations.

## Completion contract

Reproduce the direct boundary and baseline. Specify trust and normalization, alternatives, bounded feasibility, failure behavior and falsifiable direct comparisons. Freeze one design and ledger, reconcile all three independent reviewers, verify any changes, reconstruct scope and run a fresh final cohort. Close only with required local design checks passing and no unresolved validated P1/P2 or required actions. This does not certify implementation.

## Sources of truth

`AGENTS.md`, `.agents/PLANS.md` and the build-design skill govern this operation. Product sources in precedence order include `docs/design/memorii_spec.md` (candidate and provenance), `docs/IMPLEMENTATION_RULES.md` (typed boundaries), `docs/design/entity_extraction_pipeline.md` (source qualification, reader), `docs/design/conversation_graph_qualification.md` (independent proof), `docs/design/belief_graph_reconstruction.md`, `docs/design/belief_extractor_world_evals.md` (oracle isolation) and `docs/design/prompt_contracts.md`. No persisted or event contract change.

## Current state and progress log

- 2026-12-11 LA, intake. Selected Level 1 and a single bounded design. Identified actual extraction checkout at `/Users/nandaraghunathan/.codex/worktrees/extraction-recovery/Memorii`, HEAD `2577e8248271b558e3bcf4067ca84f72cc8d568b`. Exclude main checkout entirely. Recorded initial 38 changed files with status and SHA-256 in `/private/tmp/memorii-direct-meaning-design/initial.json`, digest `b01799ecdbe6443f80d455359380d03724fb1525c4b88fa1267462ada551a754`. These are inherited control inputs, outside the change set.
- Preflight. Mapper found one direct loop, two origins, one shared binder and no deployed extractor constructors. Confirmed from actual callsites. Recheck the observed limits before selecting the design.

## Next action

None. The design is closed. A separate implementation effort can start with the controlled direct-class comparison.

## Requirements ledger

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| DQ-01 | Direct isolation and parity | User, world eval design | Required | One call per identical envelope, empty graph, no writes or extra remote attempts, labels inaccessible until outputs freeze | Specified |
| DQ-02 | Locate losses before normalization | User, reconstruction design | Required | Recompute all 27 receipts per arm with unchanged scorer, separate availability, binding, roles, proof, policy and citation ceilings | Measured |
| DQ-03 | Qualify source meaning independently of proposal names | User, conversation qualification | Required | Exact coordinates and ordered arguments, positive and contrast tests, distinct review and authorized proof, no promoted unsupported input | Specified |
| DQ-04 | Open normalization for types and relationships | User | Required | No label, world, language grammar or alias branches. Preserve original labels. Require unique contextual two-way match with direction checks. Abstain on underspecification | Specified |
| DQ-05 | Recover missing candidates without laundering failures | Saved reports, user goal | Required | Separately measure source-first proposals, invalid original members stay invalid. No invented references or inheritance of proof | Specified |
| DQ-06 | Fail closed for authority, lifetime and resource limits | Spec, pipeline, prompt contracts | Required | Local processing grant, no oracle or extra egress, isolated failure, bounded runs, deterministic replay from frozen outputs, disabled default | Specified |
| DQ-07 | Falsifiable comparison | User, world eval design | Required | Paired direct experiments with exact and diagnostic metrics, positives and negatives per language, predeclared stop and rollback | Specified |
| DQ-08 | Traceability and closure | AGENTS, PLANS | Required | Freeze, identity checks, authority map, independent reviews and exact delta | Verified |

## Existing-system analysis and production_entrypoint_bindings

Read-only mapper preflight confirmed against HEAD plus initial manifest. E = `evals/source_extraction`, C = `memorii/memorii/core/semantic_ingestion`. Used `rg` over Python in E and `memorii/memorii` for `BeliefAwareEntityExtractor(`, `make_session(`, `session.extractor.extract(`, `extract_only`, `create_stanza_only_candidate(`, `qualify_candidate(`, `resolve_source(`, `score_reviewed_extraction(`, `score_extracted_statements(`. Count callsites in the selected chain, excluding tests. Other constructor sites E/`belief_extractor_eval_fixture.py:210` and E/`run_belief_extractor_evals.py:128` exclude this loop. Zero deployed constructors by design. No new execution behavior is claimed.

| Requirement | Trigger and root | Call and authority | Validation, read and outcome | Proof and count | Status |
| --- | --- | --- | --- | --- | --- |
| DQ-01, DQ-06 | E/`run_belief_world_evals.py:705,716,485` direct selection | `_vineyard_execution(root,settings,credential,replay_graph=False)`, `_session(deliveries,bundle.scope)`, `make_session` at 170. E/`belief_worlds/producer.py:195,221,246,255` exact envelope, injected processing, permit, SDK, model, manifest, pack, policy and clock | `InMemoryBeliefGraph(scope=bundle.scope,clock=session.clock)`, `session.extractor.extract(message,graph)` once per locator | One loop at 493, one session factory call, E/`test_vineyard_reconstruction_entrypoint.py:78` | Existing direct control |
| DQ-02, DQ-03 | C/`belief_entity_extractor.py:161,193,213,239` | Validate digest and host, permit per dispatch. `runtime.extract(request=request,source_text=message.text,journal=journal)`, two origins C/`stanza_only_runtime.py:111,134` | C/`stanza_only_candidate.py:166` source range, digest, origin, selection, language, analysis and proposal. `qualify_candidate(message,candidate,self._qualification)`. Existing evidence owners at 246–317. `extract` at 483 uses `resolve(source,graph)` then `assess(resolved)` | Two routes, one shared binder and qualifier. E/`test_belief_aware_extractor.py:213,246,271` and `test_business_source_evidence.py:314` inspected | Existing baseline. Independent facts can survive no candidate |
| DQ-03 through DQ-06 | Same real direct loop and checked source boundary | Proposed local capture after verified binding, blind read after assessment. Details in design. No new CLI or service root | Separate immutable review output only, no graph or assertion inputs from review | One real insertion site. Zero current meaning reviews | Specified only. Disabled or missing local resource gives no semantic result |
| DQ-02, DQ-07 | E/`run_belief_world_evals.py:495,507,511` after all results | `score_extracted_statements(supplement,reference_graph,messages,results)`, `score_reviewed_extraction(review,messages,results)` | E/`belief_worlds/reconstruction_scoring.py:629` and `reviewed_extraction_scoring.py:99` produce separate reports | One pair in direct loop. E/`test_vineyard_reconstruction_entrypoint.py:124` | Existing strict control. New measurements specified only |

## Milestones or experiments and feasibility evidence

One milestone to specify and challenge the direct workflow. Outputs are this ledger and one contract. Verify by saved-result audit, counterexamples, structural checks, focused owner tests and two independent cohorts. No implementation milestone.

- 2026-12-11 LA, evidence. Could predicate renaming fix the score? Revalidated result schemas and equality of 27 ordered source receipts and phases, code and reviewed-label hashes, then compared both recalculated scores to the saved reports exactly. From the scorer's directed candidates remove only the predicate comparison in a separate count. Preserve modality, polarity, attribution, and exact evidence on that same candidate. Only 7 and 0 survive, 0 qualified in either. This is an upper bound.
- Could existing evidence do the rest by span join? For each unverified reference pair join two different exact occurrence spans within one source statement's roles, ignoring semantic direction for this deliberately generous bound. Only 13/68 and 3/4 have such coverage, zero with identical first clause span. Co-location proves neither role nor semantic equality. Reject both shortcuts.
- Could deterministic gates exclude obvious mismatches independent of vocabulary? A disposable Python tuple probe on “Íñigo catalogs Lúmen.” and “Íñigo cataloga Lúmen.” passed 44 checks. Per language two positives under unused labels, 14 single mutations (role order, citation, cue, six receipt fields, five axes), empty and duplicate readings, four invalid bidirectional/reverse answers. Exact tuple equality, one reading and answers (yes, yes, no) were necessary. This verifies decision logic only. No model quality evidence.
- Historical local trials in `docs/work/extraction-runtime-design/general-graph-extraction.design.plan.md` at 415 and 529 and `extraction-recovery-fixes.implementation.plan.md` at 627 motivate abstention. Inspected Qwen's nine checked-in judgments, including the false positive for a report. NLI counts are historical workplan evidence, raw files unavailable. No qualification by model agreement.
- Focused control and identity tests passed locally, 118 passed, 61 deselected. No runtime implementation was exercised beyond the controlled direct test scope.

## Non-goals, alternatives considered and decision log

No memory mutation, new authority, adjudication using evaluation labels, new graph vocabulary or provider route. 2026-12-11 LA. Chose separate source-first review and role-preserving normalization over aliases, additional grammars, or model votes for truth. See design sections on alternatives and qualification. Existing qualification remains the only source of qualified results. Any future change to what can be stored needs a separate decision. The trial is optional and disabled by default.

## Assumptions and open questions

The baseline is factual for these reports only. No trusted external semantic catalog is assumed. Local model usefulness, latency and the value of the extra evidence are empirical questions with a stop rule. A pinned offline model and independent contrast annotations are future trial inputs. No external decision needed to specify or decline the trial.

## Identity and coordinate hygiene

| Surface | Identity | Class | Owner | Disposition | Proof |
| --- | --- | --- | --- | --- | --- |
| Design and record | `direct_semantic_qualification.md`, `direct-meaning/design.plan.md` | Behavioral | Extraction design and work tracking | New | Relative link and identity checks |
| Core and evaluator | `BeliefAwareEntityExtractor.extract`, `ExtractionResult`, `StanzaOnlyCandidateV1`, `SourceReference`, `SourceMessage`, `InMemoryBeliefGraph`, `score_reviewed_extraction`, existing CLI and report version | Behavioral and existing protocol | Direct chain above | Retain | Baseline and direct tests |
| Proposed internal types, states and fields | `MeaningProbe`, `MeaningReview`, `aligned_for_review`, `different_specificity`, `conflict`, `unresolved`, typed receipt, reading, occurrence, ordered role, state, decision and availability fields in design | Behavioral | Local review only | Future, no exported names or persisted schema | Validate names and diagnostic mutations before implementation |
| Local prompts and their conformance cases | `source_meaning_read:v1`, `source_meaning_compare:v1` | Behavioral refs with initial protocol versions | Prompt registry and adapters | Future only | YAML, nested schema, registry, diagnostics, fixture, test selector and report mutations required then |
| Evidence | Requirement column, review snapshots, dates and counts | Traceability | WorkPlan only | Keep out of durable identifiers | No exception added |
| Other surfaces | No new shipped files, CLI, generated IDs, tests, CI names, registries, migration identifiers or fixtures | Unchanged | Existing owners | Preserve | Two-path delta |

`rg` found no prior definitions of the proposed identities in product, design or eval roots. Existing field-aware hygiene owner and exact allowlist retained. Rejection tests span identifiers, filenames, diagnostics, configuration, workflow and report fields. Retain valid protocol versions, source text and algorithm numerals. Mutate proposed names in all adopted surfaces at implementation, including concatenations, case and separator changes. Never enroll planning names.

## Change impact and verification closure

| Path or pattern | Surface | Owner | Authority chain | Gates | Status |
| --- | --- | --- | --- | --- | --- |
| `docs/design/direct_semantic_qualification.md` | Normative design | Design coordinator | User scope and governing sources → design → later implementation contract | Link, identity, matrix and cohort | New |
| `docs/work/direct-meaning/design.plan.md` | Documentation only | Coordinator | Measurements → ledger → review and closure | Scope, evidence and links | New |
| Initial manifest including 19 modified and 19 untracked files across `docs`, `evals`, `memorii` | Inherited code, tests, fixtures, design and tooling | Prior work, isolated by manifest | Fixed source and authority chain, no editing | Status and per-file SHA-256 equality | Preserved |

Base for this operation is HEAD plus initial manifest. The earlier branch commits relative to merge base `2dab86dbfb1b828ddcedda2edf24bc895ac9de99` are inherited as well. Staging overlays two Markdown paths only. No dependent generators, code registrations, pin changes, protocol migrations, cardinality changes or new workflow jobs. Existing `.github/workflows/pr-gates.yml` Static Analysis line 183 invokes the identity check on Linux Python 3.11. Only the local design subset is required, no PR or release parity claimed.

## Failure and operational analysis and verification strategy

See design failure section and direct evaluation matrix. Requirement-to-proof mapping follows. Future criteria are tests to build, not executed claims.

| Requirement | Local design evidence | Future direct-class proof |
| --- | --- | --- |
| DQ-01 | Direct isolation tests and constructor map | Capture enabled/disabled parity with authorization and graph spies |
| DQ-02 | Saved source, score and upper-bound checks | Full per-stage counts with binding failure and missing trace |
| DQ-03 | Independent evidence joins and structural negatives | Proof grant removal, wrong arguments, actor, scope and origin mutation |
| DQ-04 | Ambiguous type and predicate counts, historical counterexamples | Fresh bilingual equivalence, swapped direction and specificity negatives |
| DQ-05 | Evidence overlap ceiling | Missing link recovery in separate blind view, no backfill |
| DQ-06 | Pipeline, validator and runtime inspection | Probe budget, malformed output, snapshot, revoke, retry, isolation, rollback and leakage tests |
| DQ-07 | Unchanged rescoring and controls | Frozen challenger comparison, failure floors, no graph execution |
| DQ-08 | Field-aware scanner, mutations and two-file inventory | Recheck concrete contract surfaces when implemented |

## Evidence log

Saved direct artifacts under `/private/tmp/memorii-vineyard-mention-coverage`, SHA-256.

- `live-luna.json` `8db79635058d17d8bcc3bcaa5a5a1b5e715857ebc06b02662623729f9208b6e3`
- `stanza.json` `80406519672c304cc64cdb4020cf43d3de02515a361dbaa309a322d02c14d88a`
- Code `3aa544a0bc3f23d60124b22dc508258dd5fe2a8414564e0a8fa94142fc74cfdf`, reviewed labels `c402bf64e3e61d61b17cfa4b2195941a780da289c07215092e955539abb36ba3`. Load `ExtractionResult.model_validate_json` for each case and call `score_reviewed_extraction` with `read_vineyard_extraction_labels` and the `load_vineyard` deliveries plus release. Verified identical outputs, attempt bounds live 26–27 vs zero for forced fallback. No new live run.
- Local macOS Python 3.12. Baseline controls and coordinate mutations, plus owner scanner, passed. Commands from recovery root in fresh shells.

```sh
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 PYTHONPATH=memorii:evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps
/Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -m pytest -q -p no:cacheprovider evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_vineyard_isolation_scores_the_extractor_without_the_replay_consumer evals/source_extraction/test_vineyard_reconstruction_entrypoint.py::test_reviewed_score_accepts_unseen_labels_and_checks_qualification_on_the_exact_citation memorii/tests/unit/tools/test_identity_hygiene.py -k 'vineyard_isolation or reviewed_score or fixed_coordinate_corpus or behavioral_protocol or retired_requirement_coordinates or vineyard_serialized_report'
cd memorii && PYTHONDONTWRITEBYTECODE=1 /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json
```

Links, Markdown and overlay check. Resolve each Markdown target relative to source in staged overlay or underlying checkout. Apply owner Markdown scan to both. Require only the two expected additions relative to initial manifest, repeat full scanner after publication. The initial synthetic link check needed lexical resolution before the destination directory existed. Fixed the check and verified both documents.

## Delegation and cost ledger

Coordinator is sole design writer. Preflight `code_mapper` used low-effort inherited model for the bounded, read-only Spark role since no Spark override was listed. Completed before drafting, confirmed actual counts and boundaries above. Reserve Terra reviewers for this coherent candidate, affected deltas and the final candidate. They read artifacts only. No concurrent writers.

## Review log

2026-12-11 LA. Coherent draft SHA-256 `957c6d159e961d4385d74dc7c07682b7854cd9900df3140f30bf409a9052aa2c`. Read-only Terra spec, correctness and test reviewers assigned respectively to governing coverage, execution/authority safety and measurability. Review snapshots under `/private/tmp/memorii-direct-meaning-design/freezes` include the ledger and input manifest.

## Blockers and limits

Three bounded feasibility checks used. Allow two coherent product remediation passes, bounded determinate conformance corrections and targeted delta checks, then fresh final approval review. No external blocker known. No broad run or permission to change authority inferred.

## Outcome and retrospective

The single design milestone is complete. The first intervention can expose and test wording differences. The second can measure missing proposals. No additional factual authority follows from those results. The main lesson is that relabeling cannot recover missing directed evidence. Baseline evidence is locally verified. Proposed behavior remains specified only.

## Review dispositions

2026-12-11 LA. Draft ledger snapshot `91303c2d9b5a66f316b092d7d15f22435946d6e95bd738a0b1b3044f2b425972`. All three Terra reviewers returned. The spec auditor found no required gap. Correctness found that the read contract excluded the source from the comparator while the compare and sanitizer sections required it. Test review found the same issue. Confirmed first, duplicate second, product priority Not applicable, changes_required, design/verification governance, contract_conformance_action. Both model inputs must be determinable. Resolved by distinct input projections, explicit whole-payload checks and mutation/visibility tests. No runtime claim or product remediation. The model uncertainty is an accepted limitation.

Coordinator evidence action. Rechecked all 62 outside-pack and six full-clause misses, equal independent proof outputs and negative polarity for the near-send. Explicitly separated the names-only trial from new blind candidates so each can win or fail independently and added projection, coverage and precision controls. Both changes remain within the selected direct loop and add no new authority or caller. The unchanged map still applies. Request targeted review of the prompt and evaluation deltas by correctness and test reviewers.

### Delta and independent reconstruction

2026-12-11 LA. The same Terra correctness and test reviewers examined only prompt payload and intervention changes against `f0fd15d6ebc7fee849ef750d02e644d72049571236d27510c61b59ded3236baa`. Both confirmed closure. The first sees text and optional language. The second sees the same text and only projected pair fields after freeze. Verified the detached projection excludes proof and leaves underlying decisions unchanged by specification. Zero validated product defects or open conformance actions.

Rebuilt scope from the request, pipeline and measured failures. Direct isolation and staged loss attribution, independent qualification, open names, missing proposals, authorization and resource boundaries, strict comparative evidence and design closure map bijectively to the eight ledger rows and eight proof rows. Independently enumerated 25 code spans from the contract. Existing behavioral owners include `Basis`, `Modality`, `Polarity`, `SourceSpan`, `SourceStage`, `qualify_candidate`, `resolve`, `assess` and current qualification states. New internal symbols, diagnostic states and two proposed prompt refs match the ledger. All passed the owner predicates. Negative probes rejected six planning tokens in delimited values and their legal Python symbol variants. An initial probe used a hyphenated coordinate directly inside a Python symbol, which is invalid syntax. Corrected the probe to use the legal underscore variant and kept the hyphen for the value test. Protocol and BM25 positives passed. Trace IDs occur only in traceability columns.

Rechecked original dirty bytes and link resolution, two proposed paths and no other change. No workflow, parser, service, registration or authority pin changed. Final fresh Terra spec, correctness and test reviewers are assigned the full frozen design independently. No overlapping writes.

### Final disposition and closure

2026-12-11 LA. Fresh read-only Terra reviewers `final_meaning_spec`, `final_meaning_correctness` and `final_meaning_test` completed whole-design review against the final manifest. No required gap found under the stated scope. Verified the payload distinction, independent proof boundaries, paired denominators and scoped authorization against actual owner code and tests. No validated P1/P2, approval blockers or outstanding required corrections. No product remediation rounds, one coordinated clarification and one delta review. Baseline accuracy, model feasibility and new qualification authority are distinct. No product gain or implementation claimed.

The tested identity is SHA-256 of the three concatenated ASCII SHA-256 hex digests of the initial manifest, reviewed design and frozen review ledger, in that order. Closure metadata is appended after review. The reviewed design is byte-identical. The local commands, measured baseline, evidence limits and unchanged-surface rules above apply. CI fields are not applicable because these local design artifacts have no PR, automated build, deployment or release in scope.

```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: f0fd15d6ebc7fee849ef750d02e644d72049571236d27510c61b59ded3236baa
tested_revision: f0fd15d6ebc7fee849ef750d02e644d72049571236d27510c61b59ded3236baa
review_ledger_digest: b879494c26770ebf29ffedb78a2178230a0c12a3c7c20cf08691690edf4751fe
tested_tree_digest: c6cef5762cbaffac927bc341462f14b635c86644a8e8f57fb6fd0a8ae90527d8
tree_state: inherited dirty baseline and two new Markdown documents
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [saved_scores, structural_controls, focused_tests, identity_hygiene, document_checks, scope_check]
passed_local_jobs: [saved_scores, structural_controls, focused_tests, identity_hygiene, document_checks, scope_check]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable
acceptance_gate_inventory: [saved_scores, structural_controls, focused_tests, identity_hygiene, document_checks, scope_check, independent_design_review]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: not_applicable
```
