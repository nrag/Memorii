# Design Review: Long-Running Release Evaluation Closure

## Review Metadata

- Review ID: long-running-release-eval-closure-2026-11-29
- Review mode: Targeted closure of the five original findings, with three independent read-only passes.
- Review outcome: Blocked for approval on DREV-001. Four evidence contracts remain closed at specification level.
- Design path: [Release evaluation](../../design/long_running_release_evaluation.md), [evidence contract](../../design/long_running_eval_evidence.md), [native continuity draft](../../design/native_host_memory_continuity.md).
- Design baseline: [Frozen inputs](closure-b6610358.tar.gz), SHA-256 `b66103588751b64114e707e5d2788e18235fd9d53382e99dd43b1d016a103181`. The eval design and evidence contract match the prior reviewed delta. The native continuity draft SHA-256 is `af85fec7eb58219a6105b618a1b8d707bd11d01e690adbe85b958d3a4a1fd574`.
- Implementation baseline: Clean source `543a2dc2e2ff7287cda314fab01ad98d93c559fd`. Reviewed installed functional evidence targets code `e4810524d536e2d9e29a00eec3f222d7313c58f4`, wheel `2d79580dee8941072c2c9c84ccff2d3c5483ed6fe07d2e0ee5a608fc0cf503c4`.
- Review date: 2026-11-29.
- Reviewers: `spec_auditor`, `correctness_reviewer`, `test_reviewer`, and coordinator. Independent passes reconciled after submission.
- Included scope: Prior finding closure, the same-source canonical writer and reader feasibility proof, current installed Pi/OpenClaw callsites, and available native recovery and host-journey evidence.
- Excluded scope: Full approval of the proposed native product design, unrelated v8 release findings, product changes, fresh live provider runs, and completed corpus or calibration claims.

## Executive Assessment

The local same-source probe passes on current source for both Pi and OpenClaw. The staged host rehearsals also cover capture, restart recall, and revocation of recent raw observations. The installed adapters still have no path from authorized older committed memory into the model. The owner has settled both continuity cases and no scope decision is pending. Formal approval and the long-running eval release gate remain open. No new P1/P2 product defect was established in this review.

## Governing Sources

The [core spec](../../design/memorii_spec.md), [storage contract](../../design/memorii_storage_details.md), [event model](../../design/event_model.md), and [implementation rules](../../IMPLEMENTATION_RULES.md) govern provenance, committed state, and scope. The [v8 installed contract](../../design/v8_release_readiness.md) governs native raw authorization and the [scoped context contract](../../design/scoped_memory_context.md) governs derived reads. Owner decisions, the [prior remediation report](2026-11-28-remediation-cohort.md), and [exact benchmark certification](../../development/benchmark_certification.md) establish acceptance scope and evidence boundaries.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| All 13 personas, multiple histories each, full set on Hermes, Pi and OpenClaw. Both native continuity cases are required. | Owner decisions and LRE-05 | Complete scope | Every required cell reaches the installed model with authorized older memory. | Current source route trace and staged host evidence review | DREV-001 open for installed binding. |
| A memory-dependent release checkpoint must exercise the decisive prior memory. | LRE-01 and LRE-04 | Complete policy | Both changed-history arms have joined commit, eligible model input, and the outcome difference, with no alternate evidence. | Current spec requires one proof per checkpoint and cell. | DREV-002 closed at specification level. |
| One purpose per judge, diverse non-OpenAI jury, offline generation and tuning, multiple dimensions. | Owner decisions and LRE-07 through LRE-09 | Complete policy | Per-binding independent audits and decisive coverage, followed by census of candidate unanimous passes. | Verified independent class denominators and end-to-end hold on insufficient coverage or a binding invalidation. | DREV-003 closed at specification level. Jury release remains unqualified. |
| Independent ontology, extraction, lifecycle and retrieval measurements. | Owner decisions and LRE-10 | Complete evidence matching policy | Exact stage, mode, configuration and independent reference labels for every applicable cell. | Inspected selectors, typed matching and rejection of cross-profile evidence. | DREV-004 closed at specification level. Exact candidate rows remain uninstantiated. |
| About three weeks of represented history with decisive older evidence. | Owner decision and LRE-06 | Complete age policy | Prospective earlier input, verified commit, intervening completed sessions, current recall and separate elapsed-time measurement. | Inspected age bound, late correction and mere narrative date cases. | DREV-005 closed at specification level. |
| A reproducible P1/P2 core workflow failure on any host or persona blocks release. | Owner decision and release reducer | Complete policy | Exact candidate coverage and no unresolved blocking result. Missing required evidence holds release. | Inspected reducer precedence and original failure retention. | Specified. No full golden run. |

## Contract And Evidence Boundaries

Native enrollment authenticates a caller for its own exact raw source. The signed capture receipt proves retention and provenance. A derived read requires publication by the appropriate typed owner and current independent authority for the recipient. Per-stage evidence must prove source, canonical commit, permission, protected bytes entering the installed model input, and dependent behavior. Source recovery, a test-controlled authority seam, a real typed writer in an unregistered fixture root, a stub response, and a live installed outcome have distinct evidence strength.

## Confirmed Findings

### DREV-001: Installed older committed-memory continuity still has no caller

- Product priority: Not applicable.
- Approval disposition: `blocks_approval`.
- Remediation eligibility: `evidence_action`.
- Confidence: high.
- Finding type: Feasibility and verification. Serves intended workflow usability and scope isolation.
- Affected scenario and prevalence evidence: Every approved Pi and OpenClaw scenario requires reuse of older facts or eligible confirmed preferences after restart and through a fresh separately authorized chat. This is an explicit first-release acceptance requirement for all included personas.
- Design location: [Installed host path](../../design/long_running_release_evaluation.md#installed-host-path) and [current native bindings](../../design/native_host_memory_continuity.md#existing-bindings-and-missing-owners).
- Governing source or requirement: Owner-confirmed continuity scope, LRE-05, and proposed NMC-02 through NMC-06 under the v8 exact-source and scoped-memory contracts.
- Expected behavior: Decisive older committed memory reaches model input through each installed adapter in both approved continuity cases with recipient authority and the original raw boundary intact.
- Design behavior: The eval requires both cases and treats unavailable paths as a hold. The product draft assigns authority, processing and recall mechanisms that have no installed callers on this revision.
- Evidence: At `543a2dc2`, the [Pi context hook](../../../memorii/memorii/integrations/pi/extension/memorii-extension.ts#L158) and [OpenClaw assembly hook](../../../memorii/memorii/integrations/openclaw/plugin/index.js#L99) call `/v1/runtime/source/recall`. [Sidecar dispatch](../../../memorii/memorii/core/harness_state/sidecar.py#L919) and the [raw owner](../../../memorii/memorii/core/harness_state/native_sources.py#L353) resolve the enrolled source, current grant, and up to four retained recent messages. [Recovered native admission](../../../memorii/memorii/core/provider/native_source_admission.py#L160) still publishes Step-1 evidence only. These five paths match the staged wheel source. The [staged host rehearsals](../../work/v8-release-readiness/milestones/release-qualification.plan.md#active-custody-candidate) exercise raw capture, restart and revocation with a stub provider. The archived no-key fixture manually supplies prospective ingress authority and a finite recipient grant.
- Impact: The current candidate cannot supply qualifying evidence for the required native continuity cells. Spec-level closure for the other findings cannot yield a release pass.
- Root invariant or contract boundary: Keep original exact-source authority and derived publication and read authority separate. An installed owner must establish the complete path from retained source through a current recipient response.
- Equivalence class and adjacent bypasses inspected: Same-chat reopen, different enrolled identity, older content beyond four-message recency, recovered signed native admission, direct canonical reader with a fixture handle, and host-context evidence using a stub. None establishes the missing installed derived path.
- Positive behavior that must remain valid: Each enrolled chat reads its own eligible recent raw messages, direct reads across sources are denied, and exact duplicate native delivery or a repeated structured operation preserves identity.
- Recommended invariant-level resolution: Deliver the linked product design's verified source authority, durable processing trigger, typed commit, current destination domain grant, and bounded native hook with final protected-release checks.
- Verification needed: On one exact wheel and pinned assets per host, capture and commit the decisive earlier evidence, exceed native recency, and prove authenticated same-chat restart and fresh authorized recall at the live model boundary. Include an authoritative correction, missing and revoked grants, wrong principal or task, and denial of the other chat's raw transcript. Run the paired differing histories and show the expected behavior changes.
- Evidence maturity affected: Existing raw path is implemented and functionally rehearsed with a stub. The prospective derived owner join is locally verified with fixture authority. The installed derived path and real model behavior remain unverified.

## Requirements Coverage

DREV-002 through DREV-005 reclose on the same reviewed design and evidence bytes. The renewed passes found no regression around multi-checkpoint proof reuse, alternative model context, all-abstain judging, wrong-stage component evidence, or simulated age being presented as real retention. This is specification closure. The eventual holdout, model juries, and exact-candidate component manifest retain their separate acceptance work.

## Architecture And Feasibility

The recovered writer change routes eligible source admission through active recovery custody. It still records an evidence-only observation and supplies neither a derived processing trigger nor a model-facing read caller. The fixture proves native receipts can be prepared and committed under prospective explicit policy through existing canonical owners. The native installation must issue and join that policy and its recipient read grant under real active custody.

## Failure, Security, And Operations

The canonical writer's exact retry returns the same terminal. The probe rejects the wrong destination, revokes the fact read, and preserves raw cross-source denial after commit. Real native socket release, owner grant issuance, suppression during release, recovery behavior of the derived route, and runtime budgets remain installed verification work. The owner has already approved testing both chat variants.

## Verification And Evidence Maturity

- Extracted frozen probe `78e87bb17fe853077a53bd0d04bb77abc135de7e24389bfa75797bd7565a6c54` into a clean archive of `543a2dc2`. Both legacy sources failed preparation with `missing_language_declaration`. Both prospective fixture paths committed once, reproduced the same terminal on retry, returned the exact committed fact in the finite protected read, and denied access after revocation.
- 15 focused tests passed on the same source archive. They cover native receipt indexes, preferences and delegations, and ordinary structured commit and protected read with fact-grant revocation.
- A temporary recency control added five later captures to each original enrolled source in the frozen probe setup. The real local raw handler returned newer turns 2 through 5 in chronological order, omitted the original in both hosts, and denied each fresh credential when asked for the earlier source. The first control assumed newest-first output. Its revised assertion follows the raw owner's documented implementation order. This is a local handler check without an installed host restart or model.
- Current route trace and staged-wheel functional record were checked separately. The staged v8 live component run reports no live provider result after the missing-model preflight. This review neither ran a model nor installed a new wheel.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Local owner join substituted for installed continuity | Fixture provisions source policy or recipient grant directly | A release pass can claim unavailable behavior | Require installed owner and model-input receipts in both chat cells | Current candidate lacks the path | DREV-001 open |
| Future quality lane accepted on partial evidence | Missing profile, audit or frozen holdout substituted by a diagnostic row | Unqualified release evidence | Enforce exact manifest binding, judge audit and complete cell reduction | Requires corpus and runner implementation | Pending execution |

## Rejected Or Consolidated Findings

The four-message limit is correct for the governing raw view. Its deliberate scope is evidence for the need for a distinct derived route. No reviewer identified a new supported P1/P2 product failure on this bounded review. Registered native source retention and the manually provisioned fixture grant were each checked and are part of the DREV-001 evidence boundary.

## Required Changes Before Approval

Resolve the installed bindings and run the discriminating preflight in the linked [native continuity operation](../../work/native-host-memory-continuity/design.plan.md). Separate outstanding release evidence includes live Hermes qualification, exact component rows and the frozen calibrated jury. Existing approvals for raw recall, restored source admission, or local canonical read provide their own evidence only.

## Non-Blocking Follow-Ups

No new follow-ups were opened in this closure scope.

## Final Outcome

The closure review is complete. Four original findings remain closed at specification level. DREV-001 remains open for installed feasibility and the long-running release gate. No formal approval or release qualification is granted.

## Review Limitations

This was a bounded review against frozen artifacts and clean pinned source. The positive fixture used a supplied synthetic language and agent authority, a no-key proposal, and a manually provisioned protected reader. Staged installed evidence used a stub. Independent reviewer agreement is not an independently implemented prototype, live certification, or product qualification.

## Implementation Follow-Up

The [native continuity WorkPlan](../../work/native-host-memory-continuity/implementation.plan.md)
now records eight actual model-input and reply witnesses for paired corrected
facts on the installed Pi and OpenClaw adapters. Both directions passed after
reopening and in a separately enrolled fresh chat. The controls denied
missing and revoked grants and cross-chat raw reads. Timing traces confirmed
that redundant canonical verification missed the existing OpenClaw hook
deadline. Reusing the original verified records resolved that failure.

DREV-001 remains open. The newer installed Pi wheel automatically committed
an assertion and correction and delivered the corrected evidence to the
real model in both chat variants with registered primary recall. The
correction was committed before registering custody. OpenClaw subsequently
passed both registered-primary recall checkpoints for an automatic
Bob-to-Ada correction with five later native turns. The reverse arm needs
a complete witness. Confirmed preferences have installed socket evidence
and paired real replies on Pi and OpenClaw. The guided OpenClaw 7B run
passed ten value-free controls and all four exact model-input and reply
checks for reopened and fresh authorized recipients.

On a populated older-archive replacement, Pi's real model received the
surviving native fact and omitted the suppressed fact. The same installed
journey denied an archived bearer, cross-chat raw access, and recall after
revocation and listener restart. OpenClaw delivered the same isolated
surviving fact. Its tool-free 7B run returned the correct content with a
native routing directive. Repeating with the installed renderer passed
the actual visible reply and revoked and archived access controls.

Installed primary tests exercised automatic correction through the
original sealed writer and denial after either process or source
revocation. The stock replacement operator passed automatic assertion
and correction, replay after losing its acknowledgement, and source
revocation with the prior history and suppression intact. A harder
interrupt immediately after preparation reproduced a separate retry
defect. The saved installed fixture committed after the retry reused its
exact persisted release evidence. A rebuilt primary worker also resumed
interrupted preparation and kept the stored row byte-identical.
Independent review then reproduced an earlier interruption in which a
pre-grant raw capture became eligible when the host retried after a new
grant. This remains a required correction. The rollback check and one
frozen candidate for all release-relevant evidence are still required
for closure. Exact artifact and model witnesses are in the WorkPlan.
