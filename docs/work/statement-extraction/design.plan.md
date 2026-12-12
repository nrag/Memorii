# Statement extraction experiment design

- Work ID: statement-extraction-design
- Work type: design
- Delivery fidelity: Level 1 direct-class learning loop
- Status: complete
- Coordinator: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: [Discovery](../source-discovery/implementation.plan.md)
- Related WorkPlans: [Discovery design](../source-discovery/design.plan.md)
- Canonical inputs: [Pipeline](../../design/entity_extraction_pipeline.md), [discovery](../../design/source_discovery.md), [prompt contracts](../../design/prompt_contracts.md), root spec, implementation rules and AGENTS
- Expected outputs: [Statement trial](../../design/statement_extraction_trial.md) and reviewed handoff

## Objective, scope and decision

The operator requests the proposed first three experiments in one direct comparison against a fresh original. Measure completion, mention coverage and relationships centered on occurrences. Keep quality separate from proof. One milestone. No paid runs by agents, no graph updates, no new qualification authority, storage, host integration, hidden tests or other worlds. Preserve default, indexed, strict scorer and examples. No new dependencies, public API, data migration, CI or release decisions. Future independent verification, meaning alignment, typed task/property proposals and populated priors depend on separate design and evidence. This is a development trial only.

Baseline codex/extraction-recovery 2577e8248271b558e3bcf4067ca84f72cc8d568b, merge-base 2dab86dbfb1b828ddcedda2edf24bc895ac9de99 plus 69 inherited paths inventoried at /private/tmp/memorii-statement-trial/initial.json SHA256 8feeb0a0f26ecc04c806ab3952b1e2b7b3c67503c740219f8f31b28dd837b96c. Work in exact nonignored candidate copy there. Protect unrelated main checkout and inherited edits. Governing priority per AGENTS. Design changes only this plan and the linked design. No normative conflicts or external decisions identified.

## Existing system and production_entrypoint_bindings

Low effort Terra mapper performing Spark role (Spark unavailable), read-only, completed preflight on this baseline. Coordinator compared non-test callsites, parent ledger and mapper. E = evals/source_extraction, C = memorii/memorii/core/semantic_ingestion. One allowed caller per arrow unless stated. Use searches on named symbols excluding test files.

| Requirements | Original trigger, owner, data, authority and result | Required proof |
| --- | --- | --- |
| ST-01 | E/run_belief_world_evals.py main:792 -> _vineyard_extraction_report:493 -> _Execution._session:175 -> E/belief_worlds/producer.make_session:184 -> direct BeliefAwareEntityExtractor, carrying ordered authorized source tuple, policy, manifest, model, credential, SDK, clock, grants and optional DiscoverySession. Exclude three replay sites :218/231/244 and meaning probe. | CLI and factory denial before dispatch, unchanged siblings |
| ST-02/03 | E/belief_worlds/meaning_trial.run_direct_messages -> C/belief_entity_extractor.py extract:554 -> _extract_source:193, _ObservedStanza:112, C/belief_entity_mentions.with_nominal_mentions -> registered prompt through C/stanza_only_luna_transport.py:139 and one _call_responses:75. Exact revision, language, digest, fingerprint, keyed grant. | Native count, authorization, valid new quotes and bad references |
| ST-04 | C/stanza_only_runtime.py:82 -> C/luna_stanza_recovery.py controller -> same dispatch closure with journal and egress or native recovery. C/stanza_luna_fewshot_adapter.fewshot_graph_candidate -> existing binder, qualify_candidate, independent proofs, resolve and assess. | Controlled transitions and direct scoped read evidence, no writes |
| ST-05/06 | E/run_belief_world_evals.py:514-594 freezes before references, score_extracted_statements and score_reviewed_extraction, then discovery_summary, receipt and private JSON. | Fresh run IDs, all sources, wrong-arm mutations, limitations, operator CLI |

## Evidence and feasibility

Prior saved directory /private/tmp/memorii-vineyard-replay/direct-discovery.9fPoIRkp, original observe and indexed, and /private/tmp/memorii-source-discovery-impl/verified-on.json. Same 27 ordered sources, labels, analysis and code. Three versus eight uncertain completions at exactly 1000 output tokens. Compare distinct bound original producer mention positions to nominally augmented native positions by source against exact reviewed spans. Of 24 accepted originals, 91/159 versus 131/159, union 138/159. Both endpoints for 33 versus 62, union 76/124. Of 48 missed pairs, 23 involve a missing delivery or inspection. Sixty-nine ordinary model relationships unsupported by qualification. Benefit uncertain, never credit this union as predictions. Measured existing direct tests 223 in 18.46s, contract and identity 329 pass and three skips in 9.74s on parent. macOS Python 3.12.16, pytest 9.2.0. No new live evidence yet.

## Requirements and verification matrix

Each row is specified and testable. Live quality remains unmeasured. Deterministic checks are prerequisites to offering the operator command. The four trials are one experimental surface.

| ID | Source and intended outcome | Proof, failing signal and sibling attacks |
| --- | --- | --- |
| ST-01 | Operator and parent direct limits | Test CLI/factory success and denial of unknown, abbreviated, duplicate, replay, probe, wrong backend or scope before credential or SDK. Preserve control bytes and selectors. |
| ST-02 | Discovery, prompt governance and budget | Registered schema equivalence, input round trip, no metadata or secret leakage, pin changes and substitution. Controlled SDK sees same original samples, exact mode limits and prompt variation. |
| ST-03 | User asks for general discovery and event reconstruction | EN/ES and mixed new names, repeated, overlapping and absent mentions, empty and >64 suggestions, wrong ID and occurrence, nested actions and edits. Verify unsupported claims remain unverified, novel types and links survive. Test partial or invalid references, dangling predicates, false completion, negation and requests. |
| ST-04 | Pipeline and retries | One authorized native analysis, no combined graph. Inject missing profile, stale fingerprint, revocation before or after dispatch, terminal rejection, unknown completion, three confirmed failures and concurrent isolation. Assert dispatch and analyzer counts, no new reads or permission. |
| ST-05 | Discovery decision | Real Stanza control and injected SDK four-arm direct run across 27 with no grade access until freeze. Full denominator and paired intersection, swapped IDs, altered budgets, sources, prompts, stale run, wrong proof, missing outcomes and usage. No promotion or scorer change. |
| ST-06 | Scope and reproducibility | Verify private files, no key in logs, receipt scanner, prompt schema, unchanged examples, original controls, documentation and narrow delta. |

Identity ledger. Only this record uses plan IDs. Profiles observe, expanded, suggested, events and legacy indexed are behavioral. New core statement_extraction.py and E/belief_worlds/statement_comparison.py, run_statement_extraction.sh and feature tests use behavior names. Existing discovery session, producer, direct runner, extractor, observer, transport, adapter, prompt registry, test conformance manifest and identity tool own extensions. New source_mention_graph and source_event_graph v1 own two YAML registrations with original output contract. No prompt assets, persisted schemas or dependency changes. Traceability exceptions none. Mutate protocol IDs, selector, algorithm, codec and decision to a planning coordinate and require rejection. Accept actual v1 and plain evidence text. Shared derived pins include conformance inventory and CLI receipts. No hand-pinned old prompt change.

Local CI ledger follows parent implementation and .github/workflows/pr-gates.yml digest 081ebf27dcbf56846e9c9cef9a6d5d2c8b2e60e8f5179fc13c0af69087315e3d. Only design documents at this step. Check relative links, header, requirement uniqueness, existing identity scanner and baseline byte samples. Future implementation runs focused direct, prompt conformance, identity and static checks. Ubuntu 3.11 versus local 3.12, full unit, host, release and operational evidence deferred. No CI parity claim.

## Review and decision log

First frozen design SHA256 acd2fba00e1dabfb08d4ce5b5c98a75e343397b96d049fccf3afd285a232dc61. Independent read-only Terra spec, correctness and test reviewers checked applicable sources, bindings and matrix, and found no material findings. Test reviewer accepted the implementation matrix and requested explicit interruption, evidence exit and mixed-origin checks. Classified as bounded evidence work under ST-05/06. Coordinator reconstruction matched six requirements: admission, prompt/budget, catalogue/events, fallback, comparison and safe operation. No new declaration language beyond the typed profile and registered observation. No independent compiler required. Inspected both CLI and application boundaries, normalized pin metadata, tests and direct fixture. Local offline recomputation confirms 159/124 denominators, 138/76 combined opportunities and 11/11 uncertain calls at cap. Baseline reports SHA256 6a1aa2af08203f6a482d444b0be98f2765760d3f85f76ea0efaeb44bb3422e0e and 95e55029b6fb3e4334c6d14b8665139627bdfbf126f4b0ee3d2c287647a5bf3a. Link, uniqueness and field-aware repository scanner passed. No other changes in candidate. Source docs and reviewed executable ownership remain unchanged.

Fresh final design cohort (three read-only Terra readers on this same artifact) found no material defects. Coordinator verified their evidence. Ambiguous repeated occurrence without a unique context remains subject to original strict rejection, an accepted limitation. No validated gaps remain at the recorded scope. Implementation and external quality are unverified at design close. CI fields not applicable because this local design review has no PR. Digest identifies the sole normative change against the initial inventory excluding the log.

```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: acd2fba00e1dabfb08d4ce5b5c98a75e343397b96d049fccf3afd285a232dc61
tested_revision: acd2fba00e1dabfb08d4ce5b5c98a75e343397b96d049fccf3afd285a232dc61
tested_tree_digest: acd2fba00e1dabfb08d4ce5b5c98a75e343397b96d049fccf3afd285a232dc61
tree_state: local_uncommitted
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [design_links, offline_pair_bounds, identity, preflight, design_cohorts]
passed_local_jobs: [design_links, offline_pair_bounds, identity, preflight, design_cohorts]
known_local_failures: []
failure_exclusions: []
workflow_identities: [pr-gates.yml]
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: false
acceptance_gate_inventory: [direct_design]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: not_applicable
```

## Next action

None. Design complete at Level 1. Implementation has its own WorkPlan.
