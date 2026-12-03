# Native Host Memory Continuity Design

- Work ID: native-host-memory-continuity-design
- Work type: design
- Delivery fidelity: Level 3. The owner requires the capability in the first public release.
- Status: active
- Coordinator: Codex main thread
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: `docs/work/long-running-release-evals/design.plan.md`
- Related WorkPlans: `docs/work/v8-release-readiness/first-release.plan.md`, `docs/work/long-running-release-evals-remediation-review/design-review.plan.md`, [installed continuity implementation](implementation.plan.md)
- Canonical inputs: [remediation cohort](../../reviews/long-running-release-eval/2026-11-28-remediation-cohort.md), [host preflight](../long-running-release-evals/host-entrypoint-preflight.md), governing v8, storage, semantic-ingestion and user-context contracts, and implementation baseline `341a779aa6d38574c786944eff8e8919d5f324a4`.
- Expected outputs: [Governed native continuity design](../../design/native_host_memory_continuity.md), [scope and retained-operation probe](native-enrollment-probe.py), and review disposition. Implementation and release qualification are separately linked operations.

## Objective

Close the remaining long-running eval design dependency by specifying and proving a supported installed path for Pi and OpenClaw to capture, commit, and retrieve older eligible memory. Require both reopen and separately authorized fresh-chat cases. Existing exact-source transcript access stays scoped to its own enrollment.

## Completion Contract

The design binds the approved host behavior to production capture and recall entrypoints, applicable memory domain owners, explicit authority, persistence, recovery, identity and verification. A bounded experiment shows which existing primitives are usable. Independent reviewers reconcile the full design where readiness permits, or record the exact missing authority or feasibility artifact. Approval of this design cannot count as installed live eval evidence.

## Scope

The new product design covers native installed continuity and the component/eval evidence needed to use it. It extends v8 native support in response to the owner's fresh authorized chat requirement. Existing raw source scope, protected response release, evidence/candidate/committed distinctions, catalog activation rules, and runtime provider contracts govern. Record product changes before implementation. The golden corpus, broad provider calibration, comparative benchmark, and release execution remain governed by their existing WorkPlans.

## Constraints And Invariants

- Select owner-provisioned local native chat, task, and principal bindings. New read authority cannot come from source text, a model output, the host request, or possession of an old chat's record identifier.
- Preserve separate raw, semantic, user-context and execution/solver ownership. A preference is admitted and independently confirmed through its own service.
- Honor configured provider permissions and current provenance. The existing native source is evidence-only and has local/no-model governance. Recognize approval for the new product outcome separately from authorization for model egress.
- Preserve signed publication, current authority and suppression at socket release, independently sealed recovery and exact candidate verification. Keep network inference outside the two-second native hook.

## Identity And Coordinate Hygiene

The incumbent task, native source, enrollment, receipt, catalog, and structured memory identities keep their owning contracts. Proposed durable coordinates and public names will be tied to behavioral purposes, with requirement IDs used only as traceability. No implementation identities are approved at discovery.

## Change Impact And Verification Closure

The working tree contains active v8 recovery and VirtualEmployee work. Read product authority at the pinned clean commit. This operation owns the new design and feasibility artifacts. Any later implementation must reconcile product changes at a new base and respect writer separation.

| Surface | Owner | Authority chain and verification | Status |
| --- | --- | --- | --- |
| `docs/work/native-host-memory-continuity/design.plan.md` | Coordinator | Owner decision, governing docs, pinned code, feasibility and review ledger | Active |
| `docs/design/native_host_memory_continuity.md` | Coordinator | Required workflow, scope and placement, production callers, acceptance gates | Draft |
| `docs/work/native-host-memory-continuity/native-enrollment-probe.py` | Coordinator | Owner enrollment, signed native receipt, exact retained source authority, legacy preparation refusal, managed canonical commit and protected scoped read | Baseline and prospective no-key checks passed on pinned source |

## Production Entrypoint Bindings

The design's binding table records installed native hooks, enrollment, managed response release, retained observation and semantic/user-context owners at the pinned source. The [release eval preflight](../long-running-release-evals/host-entrypoint-preflight.md) describes host outcomes. Existing native context paths each have one capture and one exact-source recall path, and zero older protected-memory callers. The probe establishes that a distinct retained operation is derivable only under the original source binding. With fixture policy and grants, the canonical owners accept the same prospectively sealed native source through preparation, committed projection and revocable scoped retrieval. The normal installed authority and callbacks have separate evidence requirements.

## Sources Of Truth

Core spec and storage details, event model, implementation rules, v8 readiness, durable execution and solver runtime, scoped memory context, learned ontology and base catalog, semantic ingestion and prompt contracts. Owner decision is recorded in the release eval WorkPlan and remediation snapshot. The [eval evidence contract](../../design/long_running_eval_evidence.md) governs the proof needed by release.

## Current State

The prior four eval specification findings are closed. DREV-001 remains open because both installed native adapters currently call their exact-source four-message recall route. At the pinned product commit, native capture signs and retains source evidence without invoking extraction. Both host kinds can separately enroll the same task and preserve source isolation. The pinned source reproduces original-ingress retained-operation allocation and fresh-ingress denial, and the real producer returns `missing_language_declaration` on both native inputs. The draft specifies how eligible future capture seals owner-provided source authority, along with separate processing and domain grants, current authority at protected release, and a staged installed path.

## Assumptions And Open Questions

The owner requires fresh separately authorized native chats as well as reopening the same chat. Feasibility questions are how to preserve original raw evidence authority while validating newly authorized derived writes, how to revalidate caller and domain authority through native response release, and which existing scoped owners support the required scenario families without new public or persisted semantics.

## Milestones

1. Map committed baseline paths and run concrete native enrollment and raw-scope baseline feasibility. Complete.
2. Specify product custody, input modes, domain scope, failure, rollout, and acceptance matrix. Draft and bounded readiness challenges complete. Exact intake prerequisite isolated.
3. Verify the native semantic owner join before independent product approval. Local no-key join complete. Frozen installed-implementation candidate pending narrower durable grant and trigger contracts.

## Progress Log

- 2026-11-29. Started the linked product design operation after the owner authorized addressing the remaining findings. Assigned independent mapping of host binding and release, semantic custody, and user preference policy.
- 2026-11-29. Confirmed same-task two-chat enrollment, exact-source recall denial and retained-source operation authority for Pi and OpenClaw. Drafted the product capability against the verified legacy boundary and existing canonical owners.
- 2026-11-29. Independent readiness checks identified the join from native retained source through the canonical writer to protected read as lacking positive evidence. Ran the smallest discriminating check against signed native capture and the Step-2 producer. Revised capture-time authority requirements to make the preparation refusal and its correction explicit.
- 2026-11-29. Ran the same-source positive proof with prospective fixture authority. Each real native capture used the signed store, prepared exact retained spans, produced one canonical catalog-bound assertion, and supported a finite protected reader under the distinct destination scope. Verified retry and raw and fact denial controls. The installed host gap remains open.
- 2026-11-29. The owner confirmed DREV-001 blocks release and directed implementation on the evolving v8 working tree. Froze the bounded capture-attestation semantics for the first implementation slice. Continued the installed writer and recipient design under the same approved scope.

## Evidence Log

- Implementation baseline `341a779aa6d38574c786944eff8e8919d5f324a4`. Pinned native sidecar route inventory shows source capture and exact recent raw recall. No older-memory callsite was found in Pi or OpenClaw.
- Ran `native-enrollment-probe.py` with the repository `.venv` and imports explicitly rooted in a clean `git archive` of the baseline. Both host kinds passed signed owner enrollment and capture through `RuntimeSidecar`, own-source recall and two-way cross-source denial, identical original-ingress retained-operation retry, distinct derived operation identity, and denial when the fresh ingress attempted to allocate an operation against the old source. The probe performs no semantic write, real model inference or protected socket send.
- On the same clean baseline, the probe reloaded exact ingress from the signed earlier source and confirmed no authenticated agent, local/no-model egress, and actual `BootstrapTextPreparationProducer` refusal with `missing_language_declaration` for both hosts. The enabled profile admitted the same text at classification under a fixture-only trusted declaration. The real scoped matcher independently passed finite-ID selection and wrong domain, scope, ID, recipient, status, visibility and revocation controls against a synthetic record.
- On the same clean baseline, 14 native receipt and preference tests passed, and the normal-root structured fact test passed through actual canonical commit, protected scoped retrieval, and denial after fact-grant revocation. The structured test uses a separate composition and producer fixture. It cannot establish native capture continuity.
- The probe's positive leg adds fixture-only source authority at the verified native ingress seam before capture and uses the existing no-key verified-host test composition for the writer. `ProviderMemoryService` uses `PublishedMemoryPlaneStore`, pins and loads exact retained preparation, commits from that native delivery, and returns the same operation terminal on retry. `retrieve_context` returns the same committed projection through a fixture-issued finite scope for the fresh enrolled chat and denies a wrong destination and revoked fact grant. B's native raw access to A remains denied. The probe covers both host kinds and performs no socket delivery, managed recovery activation, live proposal generation, or preference write.
- Re-ran the final probe bytes, SHA-256 `78e87bb17fe853077a53bd0d04bb77abc135de7e24389bfa75797bd7565a6c54`, against a clean archive of `341a779aa6d38574c786944eff8e8919d5f324a4`. Both baseline refusals, both prospective canonical commit and read legs with exact catalog-binding assertions, both post-commit raw denials, and the scoped matcher passed. Ruff lint and format checks passed.

## Decision Log

- 2026-11-29. New capability uses existing typed owners and keeps raw capture and raw transcript access under the original per-source enrollment. Separate product design from eval contract and implementation operations.
- 2026-11-29. Select the existing authenticated Pi context and OpenClaw assembly hooks for bounded automatic read. Run configured model-dependent derivation outside the hook after signed capture. Preserve the exact original retained-source grant and allow a separate governed derived fact target only when its writer and protected reader can prove it. Choose eligible existing H8 topic examples and keep schema expansion separate.
- 2026-11-29. Use the existing verified built-in English profile to isolate the first positive prototype. A prospective capture profile verifies the installed agent and explicit authorized language declaration before the receipt is sealed. Legacy evidence stays under its original authority. The prototype can use existing deterministic owners independently of installed live model qualification.

## Review Log

| Delegate | Read-only lane | Outcome |
| --- | --- | --- |
| `host_path_explorer` | Exact enrollment, native assembly, and protected socket authority | Mapped two-chat same-task enrollment, replacement-only restrictions and native caller inventory. Probe independently executed the enrollment prerequisites. |
| `remediation_correctness` | Source admission, provenance and writer lifecycle | Mapped the evidence-only native capture, source-release grant and missing native derivation consumer. |
| `remediation_spec` | Confirmed user-context and scope policy | Mapped PreferenceService confirmation and read semantics, including closed topic types, separate holder/agent authorization, expiry and suppression proof needs. |
| `remediation_correctness`, `remediation_spec` | Bounded readiness of the snapshot with SHA-256 `de676476ff8a6fdd087cd167ef82b2d8a8f2c72c0cd98cb3311c1132e2d7e376` | Native source through canonical committed writer to bounded recipient read is a confirmed evidence action, `Not applicable / blocks_approval / verification`. The supported H8 types and required user authority are consistent. Broad persona scope remains unproved. |
| `remediation_correctness`, `remediation_spec` | Capture-time prospective authority and legacy evidence | No conflict with the governing capture authority. The declaration is source-bound evidence under the certified profile, and the profile must still refuse uncertain or conflicting input. |
| `remediation_correctness`, `remediation_verification` | Positive probe integrity and evidence claims | Confirmed a probe variable shadowing error, `Not applicable / changes_required / verification`. Renamed the preparation request and ran the whole corrected probe from its pinned bytes. Clarified that the recipient grant is manually provisioned by the fixture, and the protected core reader cannot prove the installed credential-to-domain-grant join. Remaining installed authority is `Not applicable / blocks_approval / verification`. |

## Blockers And Limits

The required installed older-memory path is absent from the pinned baseline. Existing signed receipts lack authenticated language and agent metadata, so current preparation stops before a structured claim can be admitted. The positive fixture proves the owner join on a prospective source. Production still needs real issuance and custody for source and recipient authority, a durable consumer, installed socket reauthorization and model input, and applicable provider consent and recovery evidence. The behavior remains a release blocker until verified through the installed hosts.

## Next Action

Freeze the first installed semantic slice around owner-provisioned capture and recipient bindings, durable postcapture execution, and protected native release, with the proven no-key owner join as its baseline.

## Outcome And Retrospective

Active.
