# Retrieval-first memory design

- Work ID: retrieval-first-memory
- Work type: design
- Delivery fidelity: Level 2, a bounded early real-world integration design
- Status: complete
- Coordinator: Codex, sole design writer
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: None
- Related WorkPlans: ../contextual-extraction/message-search.plan.md, ../contextual-extraction/postgres-search.plan.md and design-review.plan.md
- Canonical inputs: AGENTS.md, .agents/PLANS.md, existing Memorii design, saved Vineyard comparisons and stakeholder direction below
- Expected outputs: docs/design/{memorii_spec,memorii_storage_details,semantic_temporal_retrieval,retrieval_first_memory}.md, this record and linked independent review

## Objective

Specify how an authorized caller finds sufficient original evidence even if ingestion misses an entity or a relationship. Keep three choices open at stakeholder request. No implementation.

## Completion Contract

Bound the Level 2 trial with measurable behavior, ownership, failure and proof plans. Reconcile sources, mappings, identities, evidence, initial and fresh full independent review. No unresolved validated P1/P2 or mandatory conformance gap at this scope. Production selection, rollout and release approval are excluded.

## Scope

Existing architecture plus a detailed message retrieval contract from admission to evidence handoff. Keep the duration and quantity of supplied context, evidence selection strategy and missing-evidence follow-up policy open. Include operational constraints independent of those policies.

## Constraints And Invariants

Keep six domains, source governance, redaction, permission, lifecycle, provenance, validation and simulator isolation. No hidden graph fallback. Preserve unrelated edits and prior experiments.

## Sources Of Truth

AGENTS.md order. The product spec, storage details, event model and implementation rules govern the current system. Temporal, ingestion, prompt, runtime, simulator and scoping documents refine it. Research and stakeholder requests motivate a target, without amending existing production behavior by implication.

## Current State

Level 2 contract reviewed and approved on codex/extraction-recovery at bc2816c13d0e582e589efd4fb616e02b74f8dc76. The default checkout predates the experiments.

## Assumptions And Open Questions

Use Level 2 because the intended reader and Postgres trial must have real scope, consistency and failure semantics. Defer Level 3 rollout, broad infrastructure, operational certification and Level 4 compatibility breadth. This is one coupled contract with no independently shippable milestones.

## Milestones Or Experiments

Reconstruct existing owners and evidence. Draft and freeze one integrated contract. Review the draft, reconcile bounded corrections, then independently review the final target.

## Progress Log

2026-12-16. Opened scope and identified saved comparisons in the extraction worktree. No new experiment authorized.

## Evidence Log

Before edits, git status --porcelain=v1 -uall SHA-256 a8fb7cc2b8ef035d8caac4bc066c060e786c1b4b8ae5a9c36ebb0605faf7f98f. Tracked binary diff SHA-256 bbf9cc33052040d6ee9ca8d4aa0a13f1ec8d59c0e2fa366c3b32d09b0c9d6421. All unrelated files excluded.

## Decision Log

The user requests a design update followed by a design review. No live or harness run. Keep context sizing, selection and follow-up policy experimental.

## Review Log

Budget one coherent review, up to two bounded remediation batches if justified, and one fresh full final review. Stop on an external decision, nonconvergence or a shared unresolved boundary.

## Blockers And Limits

Scope excludes choosing production policies or asserting transfer from one world.

## Problem Definition

A user needs a verifiable answer about messages. Today an enrolled client can ask for a short recent slice, and a scoped client can request typed context. Neither finds linked message evidence with query relevance across the permitted history. Loss during pruning and reasoning errors are separable. Search must also work on messages whose annotations failed.

## Requirements Ledger

| ID | Requirement | Source | Priority | Acceptance criteria | Status |
| --- | --- | --- | --- | --- | --- |
| RF-01 | Canonical retention independent of enrichment | Spec 6.1, storage 1, event model | core | One committed occurrence on retry, interrupted observation private until receipt, original bytes searchable after restart without model | specified |
| RF-02 | Exact local access through protected handoff | Storage 2/5/9, native continuity and scoped contracts | core | Zero cross-enrollment candidates, statistics or releases. Invalid permits yield no completed payload | specified |
| RF-03 | Scoped multi-channel planning and replaceable projections | Spec 10/11, storage 6/7, stakeholder Postgres trial | core | Lexical matches survive cold, absent or stale optional channels. No model, database or network required for local lexical | specified |
| RF-04 | Provenance and time across multi-message discovery | Temporal retrieval and memory from observations | core | Backdated revision cannot leak into prior cut, unsupported cut unavailable. No cross-branch links or false corroboration | specified |
| RF-05 | Explicit budgeted selection and repeat search | Stakeholder open decisions, pilot observations | core | Keep three policy slots independent. Unknown configuration disables. Detect lost dependencies, retries and exhaustion without reset | specified, choices open |
| RF-06 | Cited evidence output, typed abstention and reader separation | Spec 6/10, implementation rules and prompt contracts | core | Every released message resolves to the snapshot. Reject invalid ranges. No claim promotion, action or structured fallback | specified |
| RF-07 | Operability, replay and reversibility | Storage 6/7, native protected release | essential | Discard stale worker, fail on partial coverage, no orphan reuse. Opt-out leaves existing reads unchanged | specified |
| RF-08 | Separate and auditable measurements | Storage 8, simulator isolation, stakeholder | essential | Sealed paired inputs and independent grading across retention, search, selection, answer and cost, with no answer key in retrieval | specified |

## Non-Goals

No production change, implementation approval, new prompts, stored schema, automatic agent hooks, cross-user access, migrations, notification, benchmark certification or provider execution. Only the architecture and comparison interfaces are under review.

## Existing-System Analysis and production_entrypoint_bindings

Preflight by retrieval_mapper before design edits, read-only code-mapper role, same inherited model available here. No separate Spark model selected. Coordinator checked against checkout bc2816c13d0e582e589efd4fb616e02b74f8dc76. Paths below relative to memorii/memorii, tests to memorii/tests. Search non-benchmark and non-simulator production Python call expressions and native route literals in integrations with rg. Counts are static callsites, not evidence of execution.

| Requirement | Canonical trigger and composition root | Exact callsite and arguments/authority | Owner chain and outcome | Proof and caller count | Status |
| --- | --- | --- | --- | --- | --- |
| RF-01 | Core native capture at tools/runtime_operator.py:1512, RuntimeSidecar.for_managed_installation | core/harness_state/sidecar.py:407,430,1111, credential plus task/source/session, delivery ID, text | NativeSourceService.capture -> retain_native_source with ingress, digest, fence and live task -> writer -> spooled record_observation -> resolve_enrolled_runtime_source -> persistence/runtime_api.py:310 checks the task-wide 64-pair bound via runtime_repository.py:259 before receipt. Retention alone private | Two clients, one service call, integration/test_native_source_capture.py:52, test_runtime_source_authority.py:141 | existing, preserve |
| RF-02, RF-04 | Same managed root, separate source recall | native_sources.py:389, enrolled secret plus exact scope and separate read grant. stores/sqlite/native_receipts.py:67, namespace, task and scan ceiling plus one | Check epoch, origin, authority and receipt in partition transaction, recheck release through sidecar.py:690,743. Existing four most recent only | Two clients and one service call, integration/test_sidecar_socket_release.py:238 | existing, no implied search permission |
| RF-02, RF-03, RF-05, RF-06 | Proposed enrolled operator search only at same root | Proposed runtime-source search under tools/runtime_operator.py with verified OwnerCapability, exact enrollment, protected local peer, no HTTP dispatch -> NativeSourceService.search(secret, request, profile) per design First binding, steps 1-7 | Exact task/source grants -> same-cut private eligibility outcome inside core/provider/runtime_source_authority.py -> constrained transcript plan -> deterministic search -> bounded groups -> protected response within two seconds or fail closed | Zero search callers. Require installed operator action and protected socket path in later implementation | design only, disabled |
| RF-01, RF-06 | core/provider/factory.py:161 composes ProviderMemoryService | service.py:1375,1452 sync_event(operation, operation_id, content, scope, authenticated_host_ingress, ...) -> ingestion.py:689 | Source admission, replay and conditional atomic write. Internal record at core/memory_evolution/source_admission.py:689 | Six sync_event callsites, unit/core/test_provider_service.py:627 | guarded source precedent only |
| RF-03, RF-06 | core/retrieval/planner.py and core/provider/service.py:1258 | build_plan(intent,scope,include_raw_transcript) in core/execution/service.py:174 with active_validity_only=True and task, node and solver scope, executed at :402, and core/memory_plane/service.py:505 with task scope. retrieve_context(request,opaque_host_ingress) resolves task/state grant | ScopedContextAssembler validates runtime visibility, exact namespace, mandatory and optional budgets, release. No internal source discovery | Two planner and two retrieve_context calls, unit/core/test_retrieval_planner.py:47, integration/test_scoped_context_production_binding.py:878 | preserve. Planner filtering alone cannot authorize |
| RF-07 | tools/runtime_operator.py:675,687,734,1171,1180 (last two dispatch recovery wrappers), core/storage_administration/suppression_recovery.py:115 and core/provider/service.py:1024 | GovernanceOperator.plan_forget, apply_forget, enforce_forget, owner capability, selectors and reviewed plan | suppression journal and refreshed revoked view, recovery revalidates. Search depends on that state through release | Two plan calls, one apply, two enforce, integration/test_suppression_recovery.py:54 | existing suppression. Zero trial worker or recovery callers |
| RF-08 | Direct pilot only | evals/source_extraction/pg_search/prepare,materialize,retrieve,pipeline,grade,answer modules | Isolated source histories, sealed rankings then separate grader and reader | No production callers by design | illustrative only |

The old implementation-rules spec path is historical. AGENTS and the live spec establish docs/design/memorii_spec.md. The native endpoint is one concrete binding. No automatic integration and no dependency in the core on a specific harness. Absence of the proposed bindings is expected for a design-only review. No implemented-feature readiness claimed.

## Alternatives Considered

An obligatory entity graph would gate raw access on normalization. A single summary loses exact counterevidence. Pure lexical is cheap and remains the comparison floor. Pointwise relevance can discard a necessary bridge. A persistent replicated index would amortize compute but adds a second freshness and removal problem. Choose bounded, disposable views to test usefulness first. A separate operator request protects existing latency and authority boundaries. The three algorithm comparisons in the design remain open.

## Feasibility Evidence

Saved local comparison.json under /private/tmp/memorii-vineyard-replay/postgres.hbJiprpa (SHA-256 e9ff26146ec0ceefeb8cdda2401dc9ebce7c603b7f613e033f8961fd02cdc86d) and postgres-reader-audit.lIn6uW6B (e6d4b1f2f876f7a2e7f3e7a802012bf41893454a5ce957f3342752abfafc0e56). Ranking seal 54a670a3a12c87d951d260babeacb7b4dba6fa6478a43cf4a0d75a89eb19a508. These ephemeral files are optional for resumption. Counts and limitations reproduced in the design. The Docker CPU study used 730 cached pair scores. The reader comparison reused 32 replies including all required-only controls and obtained 28 fresh Luna replies. Earlier SQLite Luna grades 26/30 including one disputed revision, 25/30 under stricter treatment. Neither independent reproduction nor deployment evidence. The earlier pilot indexed supplied histories with richer metadata than some native messages. Measure that gap explicitly.

## Failure And Operational Analysis

The design sections on binding, contracts, recovery, policy and rollout own the limits. Bounded cold lexical work is the required path. No long model call under a store lock. Exclude denied data at source. Cancellation, profile removal, redaction, unsupported backend and scope change invalidate any affected work. The trial has no canonical migration. Future scale and persistence require a separate design.

## Verification Strategy and attack matrix

| Trace | Positive and boundary | Negative family and sibling forms | Required signal and future owner |
| --- | --- | --- | --- |
| RF-01 | Same delivery twice, new delivery same text, restart, 64th task pair and exact replay | Distinct 65th pair across enrollments, different bytes under same identity, interrupted before receipt, writer race | Admission owner retains exactly the authorized occurrences, no duplicates or partial visibility |
| RF-02 | Owner and enrolled principal match, proven suppression skips a record, complete protected transfer | Bare bearer, missing owner, wrong peer, foreign, expired or mismatched binding, alias, null scope, changed generation, uncertain source pair, revoke during capture/ranking/between chunks | Sidecar and store reject without completed disclosure. No foreign row in statistics or links |
| RF-03 | Native lexical, synthetic local and Postgres over identical fixtures, exact IDs and mixed scripts | Zero model calls for legacy and attested native sources even with an incompatible profile. Synthetic partial vector build, corpus mismatch, stale analyzer, late result, lost lexical backend, failed cleanup | Planner and index owner preserve lexical coverage or unavailable. Never use partial global ranking |
| RF-04 | Revision, duplicate forward, two conflicting witnesses, at and immediately before exclusive end | Later correction or alias crosses cut, unsupported zone, missing pointer, cyclic hop, inferred origin, branch collision | Eligibility and reader preserve scope, attribution, ambiguity, isolated histories and termination |
| RF-05 | At limits, empty optional path, one new dependency | Managed two-second ceiling, one byte over including escaping, duplicate query, exhausted deadline, contradictory qualifier pruned, repeated model scores | Selection cannot overrun, missing support visible, grounded answer measured per arm |
| RF-06 | Round-trip valid nested request, valid offsets on multibyte text | Direct, nested, repeated, reordered and escaped duplicate keys, aliases, wrong version, coercion, stale citation, invalid text, denial bypass via legacy route | Decoder rejects invalid forms across dispatch and release. Order alone immaterial. Typed read cannot mutate or override graph |
| RF-07 | Restart cold after cancellation, profile withdrawal, pre-existing readers | Late worker, interrupted cleanup, publication drift, mixed versions, withdrawal in flight | Installation owner fences work, disables safely and preserves old clients |
| RF-08 | Paired sealed rankings, same reader packet, independent rendered proof review, verified signer and unseen world | Anonymous or wrong signer, future or oracle leak, per-reader input drift, silently omitted failure, warm scores sold as live | Eval owner invalidates comparisons on leakage and separates stages |

Environment matrix covers local managed SQLite and offline lexical, isolated Docker PostgreSQL and optional local models, protected native request path, offline sealed grader and separately authorized synthetic live reader. Verify each independently. Later implementation needs real permission, concurrency, restart and socket checks. No agent readiness inferred.

## Identity, change impact and verification closure

| Surface | Identity | Class | Meaning and disposition | Proof |
| --- | --- | --- | --- | --- |
| Design files | memorii_spec, memorii_storage_details, semantic_temporal_retrieval, retrieval_first_memory | behavioral | retain three, add retrieval contract | explicit backlinks and path check |
| Future source reader | NativeSourceService.search, operator profile, existing owner names in binding | behavioral | proposed method, existing owners retained | absent implementation explicitly mapped |
| Trial protocol | Operator-only command memorii-operator runtime-source search (behavioral), protocol_version 1, request, packet, link, limitation and status field inventories in Trial data contracts | protocol | names describe source evidence. No wire shipped | closed forms, new implementation needs mutation tests |
| Algorithm and data | BM25, ColBERTv2, Qwen3, UTF-8 | behavioral or external version | retain literal meanings | positive corpus, existing experiments |
| Design, investigation and review records | work IDs, requirement and finding IDs, dates, digests | planning/evidence | only metadata in plans and reports | no product naming, no exceptions |
| Executables, fixtures, schemas, registries, diagnostics, migration, jobs, shards, generated artifacts | none changed | unchanged | zero new product identities or migration exceptions | scoped diff and source search |

Use memorii.tools.identity_hygiene with .agents/identity_hygiene_allowlist.json exactly as static-analysis in .github/workflows/pr-gates.yml. For later executable surfaces require field-aware rejection of M1, M2, M3, C2, R22 and SIA-R22 in paths, symbols and structured protocol fields with fixed positive algorithm, genuine version and compatibility fixture controls. No allowlist edits. Documentation prose is not an executable schema.

| Path or pattern | Surface | Owner and authority chain | Gate and state |
| --- | --- | --- | --- |
| docs/design/{memorii_spec,memorii_storage_details,semantic_temporal_retrieval,retrieval_first_memory}.md | normative trial target | coordinator. Spec links to detailed contract, aligned storage and temporal constraints | diff, links, identity checks and review |
| docs/work/retrieval-first-memory and docs/reviews/retrieval-first-memory | work and evidence | sole coordinator, linked review | validate each immutable report |
| Other dirty paths | preserved and excluded | 144 pre-existing modified/untracked files in other work, including experiment code. SHA-256 inventory checked before freeze | no edits permitted |

Searched paths and base hashes via rg outside Markdown. Historical frozen work manifests reference prior revisions only. No active generator consumes these documents. No change to pinned event model, ingestion authority, prompt manifest, registry, projection vectors, checksums, CI pins, shard or aggregate membership. Zero generated updates.

| Gate | Command or evidence | Result |
| --- | --- | --- |
| Focused hygiene | From memorii, python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json | passed on draft |
| Fixed identity corpus | python -B -m pytest -W error -p no:cacheprovider -q tests/unit/tools/test_identity_hygiene.py | 177 passed with shared Python 3.12 |
| Document checks | git diff --check, verify links and count three open policy rows, SHA-256 compare all unrelated paths | passed on draft |
| PR gates, product tests and live qualification | no changed executable or workflow authority, excluded from design verification | no CI, implementation or operational claim |

Known failures in owned checks at freeze: none.

## Freeze and delegation

2026-12-16. No active writer during review. Ordered candidate digest is SHA-256 of the output of shasum -a 256 docs/design/memorii_spec.md docs/design/memorii_storage_details.md docs/design/semantic_temporal_retrieval.md docs/design/retrieval_first_memory.md. First freeze 57e9312259ed4ef250fcdd7a72c7acbf719d0c659706172e24e82f8b92003106. Preflight role completed before design edits. Separate read-only spec, correctness and verification reviewers inspect the identical artifact, then fresh final roles. No review agent owns writes or live commands. Each returns whole-family classified evidence to coordinator or a concrete blocker. Budget and decision rules in Review Log. All plans and reports are outside the digest.

## Material review checkpoint

2026-12-16. Full independent retrieval_spec_pass, retrieval_correct_pass and retrieval_test_pass closed on the first freeze. See docs/reviews/retrieval-first-memory/initial-architecture.md (structure validated). Nine proposals reconciled into four determinate conformance actions and one predefined evidence action, zero claimed deployed defects. The design writer resumed after review closed. No changes to existing product code, pilot, tests or grades.

The correction family binds native processing to the enrolled local/no-model restriction, operator initiation separately to storage_administration/operator.py:407, manages typed per-source verification before the shared denial at core/provider/runtime_source_authority.py:92-200, and preserves admission and release ceilings (64 task pairs, 256 receipts scanned, two seconds). This replaces the initial illustrative HTTP route with an operator-confined local request using the existing sidecar authority path. No HTTP route added. The task, planner and suppression callsites in the preflight were checked and corrected. Existing caller counts remain unchanged. The synthetic evaluator requires blind preflight of each visible proof including the disputed anonymous signer. RF-01 through RF-08 reconstructed independently against the original spec, authority and stakeholder constraints, no additions or omissions. The three policy answers remain open.

Revised freeze b58a03d250ec419ce01cf4c531b665ac8f54f59a42b0f5ae29fd395accb27a74 using the same manifest order. Identity and diff checks repeated successfully, all 177 identity tests passed. Existing planner and activation tests passed (30, from memorii, python -B -m pytest -W error -p no:cacheprovider -q tests/unit/core/test_retrieval_planner.py tests/unit/core/test_scoped_context_activation.py). No registry, pins, job, gate or generated file changes. Independently rechecked the ordered manifest, revision, seals, all 30 question results, grade totals, and all 144 out-of-scope files. Coverage witness and operator controls are proposed contracts only. Material integration changes require a fresh full final cohort.

## Final reconciliation

2026-12-16. Fresh independent retrieval_spec_final, retrieval_correct_final and retrieval_test_final verified the revised freeze, all eight requirements and prior finding closure. All approved the Level 2 design. No new material findings. Coordinator confirmed the remaining cold-start and contention risk at core/storage_administration/service.py:1746,1885. Accepted limitation for a design, with real timing checks required before any future activation. One design correction batch and two full cohorts used. No blocker at design scope.

Report docs/reviews/retrieval-first-memory/reviewed-architecture.md, SHA-256 86f7583f1a1d0b3d5dbe3d0aaa7207a1fccd2fbf2ba21e11957c505a97cf069e. Both immutable reports validated with python -B .agents/skills/review-design/scripts/validate_review_report.py and the respective path. Four design files, two plans and two evidence reports. No changes to other files or downstream authorities. Rechecked all saved question, branch and proof identities, 90 paired reader packet hashes across three conditions, complete-at-six source sets and content/citation counts using the archived JSON files. No inference calls.

## Outcome And Retrospective

Approved architecture at the recorded fidelity. A successful search needs provable access to the whole eligible population. Relevance and answer accuracy are separate. Source IDs alone do not prove that a reader had enough information. The first binding supports deterministic native work. Model comparisons use isolated authorized synthetic evidence. No production permission, winning policy or implementation follows. No attempt to change the three decisions requested open.

## Next Action

None. Any implementation requires a separate user request and linked implementation WorkPlan.
