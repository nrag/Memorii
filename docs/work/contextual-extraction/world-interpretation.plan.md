# How conversation revises a working world model

- Work ID: world-interpretation
- Work type: design
- Delivery fidelity: Level 1, research design for an isolated in-memory direct-class trial
- Status: complete
- Coordinator: main thread, sole writer
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: [Prior interpretation trial](implicit-objects.plan.md)
- Related WorkPlans: [Contextual extraction](design.plan.md), [Learned ontology](../learned-ontology/design.plan.md)
- Canonical inputs: current user direction, governing sources below, frozen source bytes and prior trial
- Expected outputs: [Specification](../../design/world_interpretation.md), [illustrative walkthrough](vineyard_walkthrough.md), this record

## Objective, problem and completion contract

A researcher needs to understand what a conversation teaches a reader before integrating it with storage. A mention-first trial could select at most 147/184 exact typed mentions from its ranked alternatives. Design a comparison where object existence can be proposed without a complete nominal mention. Walk a human reviewer through vocabulary, state, revisions and unjustified conclusions for the 25 arrivals and two independent endings. One coherent milestone. Finish after contract, feasibility, trace and identity checks, independent cohort review, reconciliation and fresh final review. Evidence quality is a deliverable. No claim of extraction quality improvement.

## Scope, constraints and non-goals

User asked for design only, no hardcoding. No implementation, changes to labels, prompts, fixtures, scoring, storage, host, CI, execution graphs, production behavior or live calls. No other world. Scope is a cold-start, source-grounded, multilingual-capable design on one English training fixture. Level 2 provider and integration performance and Levels 3-4 durable migrations, operational security, release and compatibility gates are deferred. Candidate/commit, graph/overlay, source/derived, scope, provenance, policy, direct-class and oracle boundaries hold at every level. No deviation from those invariants.

## Sources of truth and reproducible current state

At bc2816c13d0e582e589efd4fb616e02b74f8dc76 in codex/extraction-recovery, apply AGENTS.md precedence. Read docs/design/{memorii_spec,memorii_storage_details,event_model}.md, docs/IMPLEMENTATION_RULES.md, then docs/design/{semantic_ingestion_architecture,entity_extraction_pipeline,learned_ontology,contextual_extraction,grounded_candidates,belief_state_management,belief_graph_reconstruction,belief_extractor_world_evals,latent_graph_simulator,prompt_contracts,memory_evolution_runtime}.md and .agents/PLANS.md. The previous trial and original code are evidence of behavior, not authority to publish knowledge. Existing source validation and strict metrics win where a gold quote excludes an operand. Report the discrepancy.

## Requirements ledger

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| WI01 | Learn world and vocabulary without business presets | User, ontology | Required | Empty first cut, open terms, explicit concept learning and non-executable revision criteria, no gold input | Specified |
| WI02 | Interpret events, objects and relationships in context | User, contextual extraction | Required | Explain implicit and multiple objects, properties, tasks, alternatives, speaker and identity tests including abstention | Specified |
| WI03 | Revisit earlier interpretations without self-confirmation | User, specification | Required | Versioned overlays, independent lineage, counterevidence, dependent invalidation and immutable arrival scores | Specified |
| WI04 | Trace all messages | User, world evals | Required | 27 exact witness excerpts, 25 opening, two sibling continuations, changes and unknowns per row | Specified |
| WI05 | Preserve authority and data integrity | Specification, ingestion, prompt contracts | Required | Typed direct boundary, no automatic writes, validation, authorization, fork and failure matrix | Specified |
| WI06 | Falsifiable comparison | Prior user constraints, world evals | Required | Strict per-message numbers intact, identity and graph distinct, controls and leakage tests, explicit success and stop criteria | Specified |
| WI07 | Design only, behavior-based names | User, process | Required | Three documentation paths, surface and name audit, no product edit or unearned claim | Specified |
| WI08 | Assess a joint embedding predictor | User follow-up | Required | Distinguish latent prediction from evidence, compare against simpler retrieval, document data limits | Specified |

## Changed surfaces and authority chain

| Path or pattern | Surface class | Owner | Authority chain | Required gates | Status |
| --- | --- | --- | --- | --- | --- |
| docs/design/world_interpretation.md | Experimental design | Coordinator | Governing sources to specification only | Contract and design review | Planned |
| docs/work/contextual-extraction/{world-interpretation.plan,vineyard_walkthrough}.md | Process, illustration | Coordinator | Source bytes to human-readable trace only | Source, identity, review | Planned |
| docs/design/statement_extraction_trial.md | Pre-existing design edit | Separate work | No dependency | Preserve bytes | Excluded |
| docs/work/contextual-extraction/implicit-objects.plan.md, evals/source_extraction/{README.md,run_object_interpretation.sh,test_object_interpretation.py,test_snapshot_measurement.py}, evals/source_extraction/belief_worlds/{interpretation_archive,interpretation_comparison,interpretation_history,object_comparison,object_interpretation,snapshot_measurement}.py, memorii/memorii/tools/identity_hygiene.py | Pre-existing offline implementation and inventory | Prior linked work | Read-only evidence | Preserve bytes | Excluded |

Prior 13 paths digest 151012431a5ed15489f70a87313f7517f4205fed120b04dad2d170947b7aa2d8. Hash SHA-256 of concatenated sorted relative UTF-8 paths, NUL and raw SHA-256 of each file. This is a dirty worktree. No dependency on generated code, registry, compiled vector, manifest, checksum, fixture, workflow or enforcement changes. Recheck path partition before freeze and close.

## Identity ledger and production_entrypoint_bindings

Behavioral document stems world_interpretation and vineyard_walkthrough describe their contents. Plan stem, trace coordinates, requirement IDs, prior experiment identifiers, line numbers and fingerprints are evidence only. No new durable executable, protocol or migration identity. Existing commands and fixtures retain their identities. Include all proposed conceptual signatures in the name audit before review.

No production entrypoint requirement. The design excludes runtime changes. Existing direct class plus separate consumer remains the reference. Absence of a future experimental class means the experiment is unavailable. There is no implicit production fallback or synthesized result.

Read-only mapper returned the following ledger at bc2816c1, checked by coordinator with rg for classes, extract, reader, fork, bind and advance in memorii/memorii and evals/source_extraction. No existing WorldInterpreter caller. The new design must not rely on the A+C runner to create cold inputs.

| Trigger | Current caller, arguments and authority | Result or exclusion |
| --- | --- | --- |
| Source adapter | situation_comparison._messages calls vineyard.load_vineyard(root), interpretation_archive.reply_index validates messages, opening and source rows | Keep metadata behind opaque handles. Never feed the benchmark cohort to induction. |
| Direct bounded prediction | ParticipantDiscovery(message).bind, SituationExtractor(domain, joint, vocabulary).bind, Discovery.screen and validate_source | Existing literal local seams only. No current open world interpreter. |
| Existing graph | BeliefAwareEntityExtractor.extract(message, graph, trial) uses EntityBeliefReader through resolve then assess. ReplayGraph and separate consumer recheck effects. | Reference only. No candidate becomes an effect through this design. |
| Diagnostics | ProvisionalGraph(scope, authorized) and snapshot_measurement.measure(labels, snapshot, sources, identities) | Existing diagnostic projections, separate evaluator only. |

## Decisions, alternatives and assumptions

2026-12-15. Choose a working conceptual vocabulary, separate from ontology activation. Compare interpreting evidence before fixing identities against enumerating schema slots, fixed lifecycle templates and unrestricted whole-history generation. The former can preserve novel observations and trace error sources. It still requires a semantic proposer and can hallucinate. The walkthrough is a human target, never an executable seed. No user decision required for documentation.

## Progress, delegation and cost

- 2026-12-15 18:29 UTC. Inventoried scope, governance and saved trial. Verified fork layout and original source mappings. Next, freeze boundaries and draft.
- Coordinator owns all documents. Read-only world_owner_map preflight at the base revision maps inherited seams, no caller work or production proof. Spark unavailable in the model inventory, use inherited model for that bounded read. Independent reviewers will consume artifact-only packets.
- 2026-12-15 18:32 UTC. Mapper complete. Verified source-only adapter, no eligible production binding, current reader limits, literal binder and tests. Drafted human trace. A read-only check of rows, exact substrings and observation times matched 27/27. Sixteen earlier reply links, one explicit forward, 25 common arrivals and a same-clock fork. Next, document decision and evaluation semantics.

## Evidence and review log

Baseline local diagnostics under /private/tmp/memorii-vineyard-replay/object-interpretation-offline.uj2rgrb2/ include comparison.json, results.md and masked-history.json. Inspect ranked choices versus reviewed (source, start, end, type) post hoc. The historical baseline was schema-assisted and is not a matched cold-start control. Source commitments and decision criteria will be captured in the linked documents.

### Design evidence and freeze

Single design milestone. The linked specification owns contract, alternatives, lifecycle, failure and verification matrices. The illustrative walkthrough owns only human expectations. All seven requirements are specified, awaiting review. Read in that order. The primer on JEPA is a user-requested option assessment. Use the three linked primary papers in the design. No predictive model or new workstream is required.

- 2026-12-15 18:38 UTC. First freeze of specification then walkthrough, in that path order using the hash procedure above, c5bf8eb09b5e325430984f2446674d7b2b04867e9b1f6b499cda4a1e9e7ec561. Process log is separate. The earlier dirty partition is unchanged. No production, generated or workflow changes.
- Python 3.12.16 read-only inspection of the frozen prior gave the same 147 of 184 typed hits offered by each ranker. Previously selected typed hits in baseline, schema, history and competition were 126, 130, 118 and 118. All matched 26 relationships and 17 properties. For history, 20/21 correct opening identity pairs repeated the same text, with two explicit conflicts. For competition, 18/18 and three conflicts. Compared source ranges with every required operand including speakers. 34/90 property quotes and 5/146 relationship quotes exclude at least one required participant. Keep scores and call out these limitations.
- Source SHA-256 under evals/source_extraction/belief_worlds/world_drafts for vineyard_equipment_depot.json b2512b3addb8b6622fb1d50e2b3ce6c1df728c586cbcf6ae31ecdfcc6ee348be and vineyard_release_branch.json badd8c6e3b72f1134d7bc9d92d73c6b8dee8c5383c5aca3f95e3c430b654701e. Traverse chapter messages in file order then the separate ending. Check numbered row, substring, time of day, parent membership and sibling equality of time. All pass. Opening text alone is 5,037 UTF-8 bytes. Fit with derived material remains unmeasured.
- Behavioral proposals Observation, ObjectHypothesis, Interpretation, ConceptNote, BeliefRevision, WorldDelta, WorldInterpreter and interpret are internal design roles only. SourceMessage, EntityBeliefReader, reviewed sources, scorer, reference prompt identities and commands are existing retained identities. No proposed durable surface outside the three documents. Existing identity hygiene module with repository allowlist passed. Read-only field check accepts the proposed names, BM25 and events.v1, rejects WorldM3Reader, phase_2_extract, R22 and M1, distinguishes owner_id and name from requirement_id. Table audit excluded its header. Relative links, seven distinct trace rows, whitespace and git diff checks passed.
- Requested spec, correctness and test reviewers as independent read-only roles at the same frozen candidate. No implementation or paid calls. Review target includes the design only, including explanatory evaluation and optional JEPA discussion. Outcome pending.

## Review log and final audit

2026-12-15 18:40 UTC. At freeze c5bf8eb0, three Terra read-only roles checked scope and the walkthrough, feasibility, and the comparison respectively. Initial short responses lacked direct checks. Follow-ups completed source, owner and comparator inspection on the unchanged freeze. No findings requiring remediation. Accepted limitations are unimplemented proposed interfaces, unproven native and model coverage and a single training world. Coordinator verified the actor, forward and snapshot contracts in vineyard.py, provisional.py, interpretation_archive.py and the exact occurrence and identity partition in snapshot_measurement.py. Tests inspected include test_object_interpretation.py, test_snapshot_measurement.py and binding checks in the source trial. No implementation or CI evidence attributed to this design.

Rebuilt the user and repository obligations independently before final review. The earlier ledger omitted a separate trace row for the user's JEPA question. Added that process row for the existing assessment. No semantic change. Requirement evidence follows.

| Trace | Specification location | Verification and failure signal |
| --- | --- | --- |
| WI01 | Contract before inference, How the vocabulary earns its place | Inspect cold cut and changing field evidence. Future hidden header and terminology mutation must not supply examples. |
| WI02 | One arrival, two views, one proposed change | Check distinct speakers, one occurrence across 9–13 and separate loads in 17. An inferred local quote or forced join fails. |
| WI03 | Beliefs and looking back | Remove correction, repeat forwarding, compare arrival and revised views. No feedback as evidence or altered historical answer. |
| WI04 | Walkthrough, source adapter | Exact rows, time, quoted witness, origin, reply and cut checks, independent reading. A sibling as context fails. |
| WI05 | Technical seams and limits, verification matrix | Check denied, stale, partial and duplicate behavior plus operand and authority controls against canonical code. |
| WI06 | Paired evaluation | Strict plus separate explanatory and graph views. A missing observation blocks a positive decision. |
| WI07 | Changed surfaces and identity audit | Three paths, retained 13-path fingerprint, zero new executable identities, checked links and no coordinate in behavioral name. |
| WI08 | Joint embedding predictive architecture | Source review, pending decision with two valid continuations as a counterexample, no predicted state promoted. |

Reconstructed six proposed record names from the design table plus one experimental class and its interpret method. All match the identity inventory. Exact file content SHA-256 for specification 4b9d3b1cf0718f3cf8019da21da6159786d8fdd775ff47e08c1012c6bd3e9fe7 and walkthrough 9787e1dbd2d8cd809bc7fad49843201e085442d856ba200b4fa4e60e796b799d. No changed schema, count, registry or workflow authority chain. Three fresh read-only Terra roles for final scope, correctness and verification review of the same frozen design.

## Blockers and limits

Budget one baseline inspection, one trace verification pass per candidate, one full cohort, up to two consolidated fixes with targeted review, and a fresh final cohort. Escalate a material conflict or budget exhaustion once. No current blocker. No provider or generalization evidence claimed.

## Outcome and retrospective

2026-12-15 18:42 UTC. Final Terra cohort on the same frozen design. Read-only world_final_spec compared the two documents against source records, ontology and visibility restrictions. Read-only world_final_correctness checked source roles, prefix handling, identity, evidence, replay grants, fallback and staged publication against the actual adapters and candidate rules. Read-only world_final_test compared control design, leakage, ambiguity, judgment and denominator checks with the existing snapshot tests and scorer. Earlier partial reads were not counted as approval. Follow-up inspections completed all three assigned reviews. No observed material contradictions or required corrections. No product remediation round. The coordinator accepted the unmeasured coverage, grant adapter feasibility, context fit, evaluator agreement and transfer limits as Level 1 research uncertainties. No external decision required for this design.

- remaining_validated_p1_p2: []
- Remaining required conformance actions: none
- Scope of completion: design and illustrative walkthrough only. Neither implementation, live performance nor deployment is approved. No new code, prompt, scorer, schema or data. The same prefix can justify different later states, so an anticipated event is never proof. A later implementation would need a separate plan and evaluation before adoption.

## Next action

None. Level 1 design work is complete.
