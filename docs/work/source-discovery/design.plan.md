# Discover source relationships before qualification

- Work ID: source-discovery-design
- Work type: design
- Delivery fidelity: Level 1, isolated direct-class prototype
- Status: complete
- Coordinator and sole writer: Codex
- Created: 2026-12-12
- Last updated: 2026-12-12
- Parent WorkPlan: [Direct meaning trial](../direct-meaning/implementation.plan.md)
- Related WorkPlans: [Reconstruction](../vineyard-reconstruction/implementation.plan.md)
- Canonical inputs: user constraints, [pipeline](../../design/entity_extraction_pipeline.md), [qualification experiment](../../design/direct_semantic_qualification.md), reviewed direct sources and pinned scorer
- Expected outputs: [Source discovery](../../design/source_discovery.md), parent integration and this review record

## Objective and completion

A person testing the extractor needs to know whether the producer found the right participants and direction, independently of naming and authorization. One design milestone. Freeze a runnable comparison contract, validate the diagnosis offline, map authority at actual callers, review the whole design twice and resolve validated approval issues. No implementation, provider calls, held-out data, other worlds, storage, integration, Hermes, CI or release operations. Stop on an external semantic decision. Budget one coherent remediation per confirmed root followed by targeted verification. Reconstruct a recurring boundary once, then block on unresolved impact. A later implementation needs its own record.

## Authority, assumptions and current state

Read AGENTS, PLANS, memorii_spec, IMPLEMENTATION_RULES, entity_extraction_pipeline, conversation_graph_qualification, belief_graph_reconstruction, direct_semantic_qualification, prompt_contracts and belief_extractor_world_evals. Spec and implementation rules govern. The reviewed labels are scoring inputs only. Executable source, scoped grants, manifests and frozen runtime policy select behavior. The historical reader trial stays separate. No public or persisted change. The direct operator explicitly selects the experimental arm. No external semantic decision needed within this scope.

Extraction checkout `codex/extraction-recovery` at `2577e8248271b558e3bcf4067ca84f72cc8d568b`, upstream merge base `2dab86dbfb1b828ddcedda2edf24bc895ac9de99`. Initial 54 dirty paths captured by status -uall plus SHA256 in `/private/tmp/memorii-source-discovery-design/inherited.json`, digest `5d0cecaad1ed0ef188c3bad0552f0504102e73e5beb5af15617de84b70f157e3`. Stage only these design outputs and compare inventory before publication. Main checkout excluded.

## Progress

- Mapped direct capture. The existing observer sees post-adapter results and misses early exits. The saved runs can measure final results and partial nominations. The proposed architecture must distinguish missing observations from genuine absences.

## Requirements and verification ledger

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| SD-01 | Keep the real direct class | User, world eval design | Required | 27 ordered source receipts, one extract each, empty prior, zero updates, old wire preserved | Specified |
| SD-02 | Diagnose real producer loss | User, failed reader | Required | Trace both origins before conversion and through return, disposition for each row/attempt, missing data explicit | Specified |
| SD-03 | Discover participants and directed statements together | User, pipeline | Required | Open source intervals, nested shapes, no business grammar, proof or label input, bilingual and mixed fixtures | Specified |
| SD-04 | Preserve exact semantics and independent admission | Spec, pipeline, user | Required | Bound ranges and groups round trip, unsupported stays unverified, no proof transfer or read expansion | Specified |
| SD-05 | Protect permissions, costs and isolation | Prompt contracts, user | Required | No extra calls, three confirmed failures for fallback, scoped reads, no disclosure or shared collector | Specified |
| SD-06 | Make decisions reproducible | World evals, user | Required | Fixed scorer, one-to-one precision, exact deltas, stage ceilings, comparable arms or explicit inconclusive | Specified |
| SD-07 | Bound the operation | AGENTS and PLANS | Required | Only three documents, verified baseline, identity and two independent whole-design cohorts | Verified for design |

## Existing system and production_entrypoint_bindings

Mapper preflight against initial inventory, reconciled by reading the callsites.
E = `evals/source_extraction`, C = `memorii/memorii/core/semantic_ingestion`.
Searched repository Python excluding tests for `_vineyard_extraction_report`,
`._session(`, `make_session(`, `BeliefAwareEntityExtractor(`,
`run_direct_messages(`, `fewshot_graph_candidate(`, `with_nominations(`,
`qualify_candidate(` and both strict score functions. This is a design
record of real existing owners and required future extensions. There are
zero deployed constructors, zero indexed callers and zero complete trace
owners today. No live change under review.

| Requirement | Trigger and existing authority | Reads and outcomes, required delta |
| --- | --- | --- |
| SD-01 | E/run_belief_world_evals.py main:783 selects one direct root at 490. `_vineyard_execution(...,replay_graph=False)` binds ordinary forms, roster and policy. One direct session at 499, three other session calls excluded. | `_Execution._session` at 174 -> E/belief_worlds/producer.py make_session:183 -> constructor:258, one of three eval constructors. Add profile only here. E/belief_worlds/meaning_trial.py:42 owns scope and empty graph loop. Missing or duplicated input invalidates comparison. |
| SD-02 | C/belief_entity_extractor.py extract_source:168 checks source, exact authorization, selection and journal. C/stanza_luna_fewshot_adapter.py:132 precedes occurrence removal. C/stanza_candidate_extraction.py:149 precedes overlap and alias removal. | One selected transport adapter plus four unrelated eval calls. Capture locally at the named producers, runtime, qualifier and final class, keyed by source and invocation. Existing nominations at 239 and post-qualification callback at 248 miss earlier loss and empty paths. |
| SD-03 | C/stanza_only_luna_transport.py:140 selects registered graph contract then one SDK call with permit. Decode at 176. | Add closed indexed codec at these same boundaries and preserve default. Refuse missing registration, invalid source or mismatched schema. No alternate network path. |
| SD-04 | C/stanza_only_runtime.py:111/133 binds both origins. C/belief_entity_qualification.py:337 rechecks content. One class call at 247. | Per-member dispositions before independent attachments at 264, then `resolve` and `assess` on one snapshot. No graph mutation, qualification by observation or unscoped lookup. |
| SD-05 | C/luna_stanza_recovery.py:142 owns dispatch and fallback at 176. `_ObservedStanza.extract` augments the native batch. | Current source grant, egress and journal, no SDK retry. Denial or unavailable recovery remains explicit. Manifest and scoped read guards unchanged. |
| SD-06 | E/run_belief_world_evals.py:503 freezes outputs before references, then statement and reviewed scores at 517 and 521. One and two non-test calls respectively. | Preserve both. New opt-in report must record actually selected prompt and code, including early failures. No grader import into producer. |
| SD-07 | Document-only, no runtime trigger | Current mapped owners above are the implementation binding plan. Later implementation must demonstrate each new call and sibling exclusion before claiming reachability. |

## Measurement record and feasibility

Saved files under `/private/tmp/memorii-vineyard-mention-coverage`.
SHA256 values for reproducibility (local artifacts may expire).

| Input | SHA256 |
| --- | --- |
| `live-luna.json` | `8db79635058d17d8bcc3bcaa5a5a1b5e715857ebc06b02662623729f9208b6e3` |
| `stanza.json` | `80406519672c304cc64cdb4020cf43d3de02515a361dbaa309a322d02c14d88a` |
| `belief_worlds/world_drafts/vineyard_extraction_labels.json` | `c402bf64e3e61d61b17cfa4b2195941a780da289c07215092e955539abb36ba3` |
| `belief_worlds/reviewed_extraction_scoring.py` | `55f741710bfa94c60cf2f440012537ab388880a62ad7064e6a3f66bb85efcf76` |
| `/private/tmp/memorii-direct-meaning/snapshot-window/stanza.json` | `3e829ad60652ef329719c9a4078ba30fb01ddcb94adb93afa2b78434a220be89` |

On macOS, Python 3.12.16, Unicode 15.0.0. Use `PYTHONPATH=memorii:evals/source_extraction` plus the local native dependency directory. No dispatch. Load `load_vineyard(BUNDLE_ROOT)` from E/run_belief_world_evals.py, order deliveries then release by locator. Validate each saved result with `ExtractionResult.model_validate_json`. Recompute `score_reviewed_extraction` against those messages and labels and require equality to the entire saved score. Both passed. Existing Luna bounds 26–27 live attempts. Fallback 81 controlled failures and zero live attempts. Previous snapshot experiment 26 binding-unavailable and one timeout. No evidence for a new reader.

For each expected row compare exact half-open mention coordinates within that message. For simple prebinding observations join subject and object by ordinary `relationship:` or `edge:` member only. Exclude nested groups, proof and missing ranges. Compare assertion containment. These are observed counts, never complete raw recall.

| Recorded diagnostic | Luna | Stanza |
| --- | ---: | ---: |
| available / partial / unavailable | 13 / 12 / 2 | 20 / 6 / 1 |
| exact nominated mentions | 91 | 141 |
| both nominated spans | 30 | 73 |
| simple edge groups | 87 | 4 |
| correct ordered pair with covering assertion | 13 | 0 |
| also same evidence interval, independent of name or force | 9 | 0 |
| unrestricted ordered distinct mention pairs | 1572 | 3138 |
| four nearest per mention, ordered views | 782 | 1116 |
| expected pairs still available in either orientation | 26 | 55 |

Nearest test ranks by nonnegative gap, absolute difference of doubled midpoints and then target interval. Even supplying all perfect endpoints, keeping pairs reachable from either side retains only 134 of 146. Reject this pruning rule. Positions cover all 184 spans and 146 excerpts at whole fragment boundaries. Sixteen mentions repeat verbatim. Max 308 code points, 125 fragments. Round-trip also passed Spanish, mixed script, combining marks, emoji, CRLF and Arabic. Ambiguous overlapping quotation in `aaa` correctly had no one-sided unique context.

Separate structural ceiling probe used reviewed coordinates **only as synthetic binder tests**. Materialize each expected mention with null type and one-sided unique context. Use a placeholder predicate and the entire excerpt as dummy cue, real ordered endpoints and supplied attribution. Verify with `create_stanza_only_candidate` and `verify_stanza_only_candidate`, then mutate the source by one character. All 27 reverified and all 27 mutations failed. 184 mentions and 141 of 146 dummy facts bound. The five rejected rows (ordinal 4–8 of `forwarded-floor-observation`) all have attribution at [11,13) outside the nominated excerpt. All excerpts enclose both endpoints. These results test representability only. Genuine cues, semantics and force may reduce coverage further. No gold-informed extraction, score adjustment or exceptions. The 1,000-token output budget, provider position accuracy and cross-language transfer remain empirical risks. No accuracy forecast.

## Identity and affected surfaces

| Surface | Identity | Class | Owner | Decision | Proof |
| --- | --- | --- | --- | --- | --- |
| Design | `docs/design/entity_extraction_pipeline.md` and `docs/design/source_discovery.md` | behavioral | direct extractor | edit parent and add specialization | exact links, freeze |
| Record | `docs/work/source-discovery/design.plan.md` | planning | coordinator | add | planning fields only |
| Proposed core | C/belief_entity_discovery.py, `DiscoveryProfile`, `DiscoveryTrace` | behavioral | selection, source addressing and typed observations | new later | invocation/lineage tests |
| Proposed codec | C/stanza_only_position_graph.py, `source_position_graph:v1`, `memorii/memorii/prompts/source_position_graph/v1.yaml` | behavioral plus actual wire version | transport owner | new later | strict registration and fixtures |
| Proposed CLI and report | E/run_belief_world_evals.py `--discovery`, `observe`, `indexed`, E/belief_worlds/discovery.py, `discovery` report section | behavioral | direct evaluator | opt-in later | denied routes and parity |
| Tests and synthetic data | E/test_source_discovery.py, `memorii/tests/unit/core/test_prompt_contracts.py`, inline unrelated multilingual pairs and nested SDK fixtures | behavioral | direct and prompt owners | add or extend later | every branch and sibling below |
| Retained | `luna_graph_extraction:v1`, default report version 2, both original scorers, upstream code and existing operational identities | protocol or behavioral | current owners | unchanged | byte/shape and identity checks |

No proposed stored fields, graph identifiers, fixture keys, generator, job, shard, timing surface or package dependency. Schema and trace field names in the design derive from roles and states. No alias for a planning name. Existing field-aware hygiene plus mutations on code names, paths, manifest keys, wire fields/enums, report keys and CLI values required before implementation approval. Mutate planning prefixes, embedded or split coordinates, numeric milestone properties and evidence IDs in these positions. Reject them while preserving open content, actual source identifiers, dates, digest values and real protocol versions. No blanket exception. Requirement keys occur only in traceability columns.

Inherited change inventory by owner (full enumerated byte manifest above): 27 eval paths, 19 package/test paths and 8 earlier docs, plus 38 prior committed paths versus merge base. No inherited edit is part of this design delta. Parent SHA256 before staging `e0dd76a1f5b1475e0637fb63f705a4cdf68605c9d9dccef57c142607f41cc73e`. Verify all paths and bytes after overlay. No other outputs.

## Authority and verification closure

Current delta is documentation only. Future indexed wire has one new YAML, one `PromptOwner.STANZA_ONLY_LUNA_TRANSPORT` registration in `memorii/memorii/core/prompts/runtime_manifest.py` and one matching conformance owner in `memorii/tests/prompt_contract_manifest.py`. The executable runtime manifest owns registration even if older prose shortens the path. Require PromptRegistry.load and PromptRenderer, exact required keys, strict output fixture, representative rendered inputs, sanitizer/no-leakage mutations and prompt-contract dry runs. No changes to the shared YAML, examples, other contracts or their pins. No new example file. Indexed uses no demonstrations, digest of `[]`. Record that difference as a combined codec and instruction experiment, never attribute gains to positions alone.

Future opt-in receipt extends the existing report only for the selected arm. Include actual registration and example hashes in place of the unconditional control fields, selected profile, effective codec version, grant-safe source digests and ordered cohort (including both tail messages), selections, backend, model, policy and asset digests, trace availability, stages, scores, attempt and cost data. Pin all prior `_code_digest` inputs plus the codec, existing few-shot adapter, native augmentation, recovery, runtime manifest, prompt and scoring code by repo-relative path and digest. Programmatic comparison requires identical shared pins, thresholds, permissions and order. Only declared arm-specific inputs and outcomes may differ. Unknown identities invalidate comparison. Original gate and report shape stay unchanged outside opt-in. No raw prompt, response, user identifiers from external systems or secrets in new fields. Apply `scan_vineyard_report_identity` to the extended structure and include strict schema and report mutations. Missing artifacts cannot imply success.

Only affected CI owner for this docs delta is existing static hygiene, `.github/workflows/pr-gates.yml` SHA256 `081ebf27dcbf56846e9c9cef9a6d5d2c8b2e60e8f5179fc13c0af69087315e3d`, Linux Python 3.11. No new gate or pin. Local macOS Python 3.12 verification is distinct. No rollout, PR or live evidence required for design.

## Validation and attack matrix

These are implementation acceptance obligations, separate from the offline design probes.

| Requirement | Invariant and equivalent failures | Expected proof |
| --- | --- | --- |
| SD-01 | Control, observation, absent or duplicated flag, replay, active probe, cross-world selector, wrong order, label access, reordered grants | Direct calls only, original SDK request and results identical on/off, reject incompatible input before credentials. Spy reads and assert zero writes and no early oracle. |
| SD-02 | Missing, empty, malformed and partial input, bad occurrence, removed native overlap, ordinary, nested, merged and split rows, independent additions, observer exception, size cap, concurrent equal strings | Exact lineage or explicit gap, isolated source membership, separate unavailable stages and no effect on ordinary outcomes. |
| SD-03 | New names and senses, languages, shared endpoints, reversed roles, long distance, repeated text, embedded instructions, Unicode boundaries, bool/float/negative/overflow addresses, duplicate/trailing/unknown keys, unsupported wire, alias ID, malformed nested references, empty arrays and cap ±1 | Synthetic strict SDK fixtures and invalid siblings, round-trip, local rejection or envelope failure as specified. No label or grammar shortcuts. |
| SD-04 | Report, denial, question, time, lost attribution, unsupported synonym, incomplete correction, duplicate proof, expired or mixed snapshot, partial reader, same spelling different issuer | Full context required. Suppress dependent fact, preserve unrelated valid members, no authorization via name, extra read or borrowed proof. |
| SD-05 | Missing grant, changed revision/source/registration, denial before/during/after dispatch, incomplete, refused, wrong model, retry then success, three failures, invalid native manifest, concurrent invocation and replay | Assert reservation bounds and rechecks at each transition, native only after permitted recovery, no hidden call, stale capture discarded and no raw disclosure. |
| SD-06 | Identical frozen receipts, injected additions/losses, duplicate candidates, control contaminated by proof, missing ordinals, zero denominator, history mismatch, mixed origins and failed capture | Same strict results or explicit incomparable, trace losses accurate, distinct precision, cost bounds and unchanged exit gate. |
| SD-07 | Restore no selector, change manifest, mutation of identity axes or links | Default parity, narrow diff and typed hygiene. No persisted migration. |

## Decision, evidence and delegation

- Chose a joint source index over hard gating, post-hoc renaming and multiple serial calls. See decision table in the design. No mandatory new fallback model. Do not promote associations to facts. No independent semantic implementation claimed or required.
- Initial mapper (`discovery_mapper`, low effort read-only covering the Spark role, no Spark model offered) returned invocation and exclusion counts. Reconciled against real branches. Coordinator owns all edits, tests and freeze. Three concurrent Terra readers cover spec, correctness and tests, with a fresh cohort at final approval. No overlapping writer.
- Measurements are locally verified structural evidence. Proposal behavior is specified only. No novel implementation, independent reproduction, CI, live accuracy or production assurance. Release qualification, integration, hostile storage and cross-version upgrade testing deferred to higher fidelity.
- Local controls passed on unchanged implementation. 118 focused scorer and identity-mutation cases (61 deselected) and 180 direct-class and reader tests with warnings treated as errors, suites overlap. Repository identity check clean. Commands use pytest with bytecode and cache disabled, the two isolation and reviewed-score tests in E/test_vineyard_reconstruction_entrypoint.py, plus memorii/tests/unit/tools/test_identity_hygiene.py filtered to fixed_coordinate_corpus, behavioral_protocol, retired_requirement_coordinates and vineyard_serialized_report for the first run. Second includes both direct controls and E/test_direct_meaning_trial.py, test_meaning_probe.py, test_belief_entity_mentions.py and test_belief_aware_extractor.py. Static owner command from memorii is `python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json`. No Hermes, no new model or held-out evaluation.

## Review log and evidence

Initial candidate `8d38d67ed6fe24bbe9768a50c2c614ce64c58e4ceff8dcbdd94ca5d0221c0851` (SHA256 of sorted Python JSON mapping the three relative paths and `inherited` to their SHA256 digests). All links, planning-field check and inherited comparison passed. First Terra cohort read-only, no dispatch, same frozen inputs. Spec auditor confirmed the selected privacy, authority and shared prompt boundary. Test reviewer confirmed the fixed scorer and falsifiable decision. Correctness reviewer identified one P2, changes_required, runtime behavior, tier 1. Confirmed before editing. The quote-only nested shapes at C/stanza_luna_fewshot_adapter.py:26 cannot transmit positions for repeated grouped evidence, although the design required checking them. This matters to supported actions, role evidence, temporal modifiers, corrections and retractions. Frequency unknown.

One correction covers the whole family. Require indexed ranges recursively, generated member IDs, paired role groundings and a mandatory exact address comparison independent of capture. Retain ordinary uniqueness and atomic rejection. Two synthetic English/Spanish grouped binder checks with distinct controls each retained one valid action, correction and retraction (34 bound quotes). Wrong temporal evidence and swapped role grounding lost their own groups. Repeating the whole source made all groups ambiguous and rejected them. Tests exercised existing constructors and binder only. Future indexed tests must also swap equal text across contexts, remove or duplicate each field/ordinal and verify the sealed table against the retained quote set. No change to authority owner or external callsite.

The Terra correctness reviewer verified the correction on `9dfb5e850072f6a60ab90810ae7af76e09884af9d8cb458d69bf4fd462043ade`, finding the family closed. Coordinator checked parent member IDs, child keys, role ordinals and atomic rollback against C/stanza_only_candidate.py:252. The independent final reconstruction started from the user journey and failure modes. Direct selection, source discovery, conversion and attribution, proof and read limits, observability, comparison and closure all map to the seven requirements. Each key appears once each in the ledger, call map and attack matrix, nowhere else. Rebuilding the name inventory from the parent and specialist doc found the new profile and trace, codec and registration, opt-in setting and diagnostic output as recorded. All 14 relative links resolve in the overlay. Workflow hash and initial inventory unchanged.

Fresh whole-design Terra reviews (`discovery_final_spec`, `discovery_final_correctness` and `discovery_final_tests`, read-only, all completed) used candidate `00620ecb04265642ba38fa95b81001831b6912d13465b2c34827e9f2e806c569`. Spec checked prompt authority, isolation and fallback. Correctness checked the recursive range contract and handoff. Tests checked paired selection, strict scoring and coverage. No new findings. Coordinator verified the same source, authority and evidence boundaries. No unresolved validated design gaps under this Level 1 scope, sources and review method.

## Closure and outcome

The reviewed hash includes the pre-closure work record (`014fa267de9d5aac44a0c56227939d144e9b4cbfdd10e9145cf468be332beb07`). Only work record status, review and closure metadata follow it. Parent digest `4a63ea0fc82a5284ebae3f18dc61f94498fe074092eaa556466f260a06619d7d` and design digest `34526d5c4e35833fc700fc2a0fb2a80ad082c6e04bcba18b621336f2816ec173` are unchanged. This one-milestone operation is local and design-only. The PR, release SHA, automated run, parity and external-check fields do not apply because there is no CI or deployment trigger for this operation.

```yaml
base_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
reviewed_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
tested_revision: 2577e8248271b558e3bcf4067ca84f72cc8d568b
tested_tree_digest: "00620ecb04265642ba38fa95b81001831b6912d13465b2c34827e9f2e806c569"
tree_state: inherited_dirty_plus_three_document_overlay
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [receipt_rescore, structural_checks, focused_controls, hygiene, document_links, scope_inventory]
passed_local_jobs: [receipt_rescore, structural_checks, focused_controls, hygiene, document_links, scope_inventory]
known_local_failures: []
failure_exclusions: []
workflow_identities: [pr-gates.yml]
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable
acceptance_gate_inventory: [offline_evidence, identity, scope, design_reviews]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: 2dab86dbfb1b828ddcedda2edf24bc895ac9de99
required_checks_green: not_applicable
```

The key lesson is to measure generation before attributing a miss to verification. The existing fallback needs a semantic producer if its directed rows are absent upstream. Addressing alone cannot decide that meaning. The first later implementation slice is passive observation with parity on the direct class. Adoption requires new evidence as specified. No code approval, mandated spend, graph update or release decision.

## Next action

None. This design operation is complete at Level 1.
