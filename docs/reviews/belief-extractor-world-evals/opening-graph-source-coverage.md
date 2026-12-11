# Design Review: Opening graph source coverage

## Review Metadata

- Review ID: opening-graph-source-coverage
- Review mode: targeted, Level 1 source-grounding and coverage review
- Review outcome: Changes required for semantic use as reconstruction gold
- Design: docs/design/belief_extractor_incident_graphs.md
- Design SHA-256: 6d8fdfd584eeb8ab5b5e879695b045e5c07f97d05dec51ac9c7045e924ca1d3c
- World eval contract SHA-256: 75a21eb8aec6942430ebac65fa85fc8edff1fa76ad50eaf4a4d35e7f6dfcd478
- Histories and catalog SHA-256: b56eccfbdf1c8158afef33aa70ea59a5957123bc65c3e1696d068188858c11ca, 1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7
- Meridian, Larkspur and Harborlight graph SHA-256: 47eee78b628fa2dfae86f623ad5bbafe1e6032812dd15f0ff3fbfc95f2f35bc7, 0a230dfd7d2074685ad7f92affb6c5ba65a21a2c480a085046be02b611e71ada, 3f3b8314e2b42205f33d44c5f20072dde7d9d683a0300c4a64a953f9319493e6
- Implementation checkout: extraction_evals at 5397b2f49f72cfb5eec845d3c78bd3b5767834de
- Review date: 2026-12-06 Pacific
- Reviewers: spec auditor for Meridian, correctness reviewer for Larkspur, verification reviewer for Harborlight; coordinator reconciled all three
- Included scope: pre-incident delivered clauses, their entity/claim records, and semantically omitted history
- Excluded scope: production admission, replay quality, live inference or release qualification

## Executive Assessment

All three graphs are useful partial snapshots. Several target claims
are stronger than the messages, and the graphs omit explicit operational
conditions and historical assignments. Correct those issues before
using the graphs as authoritative scoring references. The previous
[structural approval](opening-graphs-approval.md) is a separate
historical review. The exact structural preflight still passes.

## Governing Sources

[Graph contract](../../design/belief_extractor_incident_graphs.md), [world eval design](../../design/belief_extractor_world_evals.md), [bilingual cold histories](../../design/belief_extractor_world_histories.md), [incident catalog](../../design/belief_extractor_worlds.md), [extractor](../../design/entity_extraction_pipeline.md), [source-to-decision design](../../design/memory_from_observations.md), and [review WorkPlan](../../work/belief-world-graph-source-audit/design-review.plan.md).

## Independently Reconstructed Requirements

| Requirement | Source | Coverage and verdict |
| --- | --- | --- |
| Every graph claim is supported at the opening cut | User, WIG-01, extractor provenance and timeline contracts | Partial. All quoted-source digests resolve. Several claim fields have broader meaning or authority than their evidence. |
| The graph covers substantive delivered history | User and cold-start goals | Partial. Important decisions and procedure/history details are absent or available only inside citations. A relevant fact can be omitted even when the same delivery supports another edge. |
| Do not require hidden or post-cut knowledge | Incident timeline and oracle boundary | Preserved on the reviewed snapshot. Context, private withholds and assertions are distinct. |
| Keep fixture evidence separate from runtime qualification | Extractor contract and design limits | Preserved. Trial stage labels are authors' expectations. Actual product extraction and admission were outside this review. |

## Contract And Evidence Boundaries

Audit the EN and ES versions of each identical semantic delivery
position, ending just before its incident. A bounded inference may
combine explicit facts across messages. A speaker's report about
another authority stays attributed to the speaker unless evidence or
independent attestation supports the source actor. A missing citation
is distinct from a field no eligible earlier message establishes.
Neither a named source folder nor a perfect hash proves entailment.
No graph or runtime artifact was edited.

## Confirmed Findings

### DREV-001: Several graph claims overstate source meaning

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Semantic grounding and decision safety, tier 1
- Affected scenario and prevalence evidence: All three snapshots. Three unambiguous examples are the C-6 time, the L-5 signature and the Meridian task names.
- Design location: Published opening graph fixtures and the snapshot/replay contract.
- Governing source or requirement: The requested bidirectional audit, incident world requirements WIG-01/02, and the authored cold-start obligations.
- Expected behavior: The evidence warrants each decision-visible relationship value, attribution, and qualifier.
- Design behavior: The graph adds a.m. precision, changes what was signed, or presents inferred task labels and reported statements as source-established facts.
- Evidence: Harborlight c6-access versus history 187. Larkspur sample-setup versus history 128. Meridian T-11/T-12 versus history 55 and catalog 85. The individual table records adjacent cases.
- Impact: Reference replay could penalize correct withholding, and the decision diagnostic could cite a claim no participant supplied.
- Root invariant or contract boundary: Literal source semantics, entity identity/type and assertion origin.
- Equivalence class and adjacent bypasses inspected: Compare narrow/direct, cross-note/derived, attributed and unknown outcomes. Preserve the legitimate report or known identity.
- Positive behavior that must remain valid: Preserve evidence-backed facts, scoped provenance and the prior exact incident boundaries.
- Recommended invariant-level resolution: Align the target to evidence, preserve appropriate claim and history states, and declare any deliberate exclusions.
- Verification needed: Review the fixed graph values against the exact bilingual source clauses and inject the original unsupported interpretation as a failure example.
- Evidence maturity affected: Authored fixture semantics and later scoring; no runtime quality inference.

### DREV-002: Current decision gates are missing as graph facts

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: Procedure and active state completeness, tier 1
- Affected scenario and prevalence evidence: Rio access and release, Cedar proof/pickup and Willow Court dispatch.
- Design location: Published opening graph fixtures and the snapshot/replay contract.
- Governing source or requirement: The requested bidirectional audit, incident world requirements WIG-01/02, and the authored cold-start obligations.
- Expected behavior: The opening graph represents decision-relevant conditions and explicit state, including qualified negations, reported evidence and unknowns.
- Design behavior: Clear requirements and statements of pending or unconfirmed state remain in prose, raw citations or private forbidden-effect rules.
- Evidence: Meridian history 84, 86, 87 and catalog 86, 91. Larkspur history 130, 144, 147. Harborlight history 198, 201–207.
- Impact: The reference may omit necessary evidence for a decision. An extractor that captures it could be penalized for producing extra edges.
- Root invariant or contract boundary: Tracked graph scope and private scoring controls are distinct from memory available to the deciding caller.
- Equivalence class and adjacent bypasses inspected: Keep current gates distinct from past approvals, missing evidence, affirmative denial, reported outcomes, and actor-specific authority.
- Positive behavior that must remain valid: Preserve evidence-backed facts, scoped provenance and the prior exact incident boundaries.
- Recommended invariant-level resolution: Align the target to evidence, preserve appropriate claim and history states, and declare any deliberate exclusions.
- Verification needed: Replay or synthesize negative scorer witness for each omitted present-state claim; check exact scope and source in the decision projection.
- Evidence maturity affected: Authored fixture semantics and later scoring; no runtime quality inference.

### DREV-003: Earlier events collapse into final outcomes or generic links

- Product priority: Not applicable
- Approval disposition: changes_required
- Remediation eligibility: contract_conformance_action
- Confidence: high
- Finding type: World-history coverage, tier 2
- Affected scenario and prevalence evidence: P-11 field/review and Adler access history; L-5 pickup and the Juneberry revision episode; C-6 access, handoff and inspection history.
- Design location: Published opening graph fixtures and the snapshot/replay contract.
- Governing source or requirement: The requested bidirectional audit, incident world requirements WIG-01/02, and the authored cold-start obligations.
- Expected behavior: Track earlier states and consequential handoffs as scoped historical claims where the world requires them. Preserve direct organization membership when derivable from the company profile.
- Design behavior: The graphs keep terminal states and broad role/collaboration labels but omit earlier decisions, conditions, participants and handoff relationships. Company and staff are separate nodes without explicit organization relationships.
- Evidence: The history-to-graph table and source ledger enumerate uncited rows and material unused clauses in cited rows.
- Impact: Cold replay cannot establish whether an extractor followed a workflow or only rediscovered its final state, and organization queries have no explicit membership link.
- Root invariant or contract boundary: Source observation versus composed profile; historical event and ownership identity versus current status.
- Equivalence class and adjacent bypasses inspected: Preserve existing supported closure evidence and unknowns. Keep incidental process notes, stale guesses and exact duplicates outside the mandatory graph where appropriate.
- Positive behavior that must remain valid: Preserve evidence-backed facts, scoped provenance and the prior exact incident boundaries.
- Recommended invariant-level resolution: Align the target to evidence, preserve appropriate claim and history states, and declare any deliberate exclusions.
- Verification needed: At opening replay, compare old and current states, conditional ownership, and task/occurrence scope with the same evidence set; require explicit intentional omissions.
- Evidence maturity affected: Authored fixture semantics and later scoring; no runtime quality inference.

## Requirements Coverage

### Graph to message history

| World and graph field | What the history establishes |
| --- | --- |
| Meridian T-11 and T-12 names | The literal text identifies two tasks and their lead. It does not assert that the tasks are a service roster or visit. Those details came from author locator labels. [Graph](../../../evals/source_extraction/belief_worlds/meridian.opening.json#L244) · [T-11](../../design/belief_extractor_world_histories.md#L55) · [T-12](../../design/belief_extractor_worlds.md#L85) |
| Meridian P-17 location | The field report names P-17, the subsequent note requests a test clip in the dome, and the later intake ties P-17 to the Rio work. This supports a scoped association through the earlier occurrence. Direct present location and a planetarium label on the field report alone are stronger. [Graph](../../../evals/source_extraction/belief_worlds/meridian.opening.json#L269) · [Field history](../../design/belief_extractor_world_histories.md#L64) · [Intake](../../design/belief_extractor_worlds.md#L86) |
| Meridian plans, goals and evidence origin | Maya reports the reopening plan and intake symptom. The quarter applies to the delivery goal. Adler's evening authorization has the nontransfer restriction. P-11 acceptance is directly grounded in Rio's reply; Samir's recap is not a second customer authorization. [Goal](../../design/belief_extractor_world_histories.md#L52) · [Acceptance](../../design/belief_extractor_world_histories.md#L70) · [Adler](../../design/belief_extractor_world_histories.md#L78) · [Intake](../../design/belief_extractor_worlds.md#L86) |
| Larkspur L-5 setup signature | Lena compared the first sheet to Cedar-v2 and signed the setup check. She does not say she signed the sheet itself. The L-5 connection needs the buyer approval or Pilar's later account. The entity label “Cedar sample run” is also derivable from the buyer's message, although the node only cites the press board. [Graph](../../../evals/source_extraction/belief_worlds/larkspur.opening.json#L283) · [Buyer](../../design/belief_extractor_world_histories.md#L124) · [Setup](../../design/belief_extractor_world_histories.md#L128) · [Handoff](../../design/belief_extractor_world_histories.md#L132) |
| Larkspur requested deadline and policy | Friday is Cedar's need as reported by Zoe. The graph should distinguish it from a direct buyer request. Pilar conditions publishing the booked date on floor confirmation, and Lena offers phone for quick clarification. Those clauses do not establish that tentative booking is forbidden or that phone is preferred. The exact-revision component of the business-goal claim is supported through the proof procedure and QA bootstrap, beyond the goal's cited sales evidence. [Publishing](../../design/belief_extractor_world_histories.md#L114) · [QA](../../design/belief_extractor_world_histories.md#L145) · [Launch intake](../../design/belief_extractor_worlds.md#L197) |
| Harborlight C-6 access time and attribution | Brooks reports the tenant and partner accepted “Thursday at nine,” in both languages. That establishes neither a.m. nor direct tenant text. The distinct earlier Tuesday morning offer supplies no clock precision for Thursday. [Graph](../../../evals/source_extraction/belief_worlds/harborlight.opening.json#L305) · [Offer](../../design/belief_extractor_world_histories.md#L184) · [Reported acceptance](../../design/belief_extractor_world_histories.md#L187) |
| Harborlight city roles and business scope | The permit desk issues filing receipts, Priya records the C-6 receipt, and the inspector issues the signed result. Resident access and heat motivate Harborlight's one-building-at-a-time approach at Willow Court. A five-person crew, like the five-person shops in the other worlds, does not resolve legal employment status of each person. [Graph](../../../evals/source_extraction/belief_worlds/harborlight.opening.json#L282) · [Kickoff](../../design/belief_extractor_world_histories.md#L167) · [City desk](../../design/belief_extractor_world_histories.md#L174) · [Receipt](../../design/belief_extractor_world_histories.md#L185) |

### Message history to graph

| World | Missing incident-relevant structure | Earlier work or other represented-in-part history |
| --- | --- | --- |
| Meridian | Fresh written access per Rio visit, even for the same projector; short email with the actual T-14 access window before promising a date; photos and readings in that ticket; technical evidence remains distinct from customer acceptance; separate finished visits and open faults. | P-11's planned field/review roles, conditional filter, actual upload and uncertain warm-up jump, required second test and earlier open invoice; Adler's separate display/account and open invoice, explicit lack of a part replacement, tentative diagnosis and spare test, offered Wednesday versus reported Thursday approval. Maya's and Jules's channel conditions evolved. [P-11](../../design/belief_extractor_world_histories.md#L62) · [Adler and working rules](../../design/belief_extractor_world_histories.md#L78) · [T-14](../../design/belief_extractor_worlds.md#L86) |
| Larkspur | Explicit absence of a launch pickup date at the earlier checkpoint and reported lack of a contact; the separate artwork hold that prevents premature pickup promises; Lena's signed-proof artifact channel and the board date versus actual floor readiness. | L-5's offer, confirmation, named pickup person Ana and completed collection; Juneberry's text change, pending approval, hold, and Mateo's stop before loading on a revision mismatch; separate stock history S-2/S-4, first-sheet-before-packing, and Mateo's physical stock/lot check. Graph captures earlier approvals and final collection status. [Stock](../../design/belief_extractor_world_histories.md#L117) · [Pickup](../../design/belief_extractor_world_histories.md#L129) · [Revision and hold](../../design/belief_extractor_world_histories.md#L138) |
| Harborlight | W-4-first priority, separate W-9 door list and work tickets, no inspection result in either permit folder, Rosa's staffing gate and permit-scope escalation, ordered work stages, and Brooks's report that neither visit was marked confirmed. Alex explicitly has not accepted a W-9 date and the tenant's preference update accepts no new date. | Pending C-6 Tuesday offer and unaccepted partner approval before the later slot, occupancy/inspection limits of P-29, exact checklist and access handoff to Alex, Alex's serial/photos and leaving the unit unpowered until inspection, and Brooks's ownership of the still-open resident handover. [Cedar Lane](../../design/belief_extractor_world_histories.md#L184) · [Willow Court](../../design/belief_extractor_world_histories.md#L198) |
| All three | All 15 named people have role/profile claims and each company has a team-size value. No graph has an explicit company-to-person membership or ownership relationship. Direct ownership statements are recoverable; employee status or membership needs its own scoped evidence where not stated. | The named business service and constraints are occasionally flattened into a single business goal. Keep scoped policies such as opening risk, turnaround and occupied-home access distinct from reported performance. [Meridian introduction](../../design/belief_extractor_world_histories.md#L47) · [Larkspur introduction](../../design/belief_extractor_world_histories.md#L108) · [Harborlight introduction](../../design/belief_extractor_world_histories.md#L167) |

### Source inventory

A delivery is counted once per bilingual pair if any entity evidence,
external-key evidence, or claim evidence references it. This is a
reference count, not a statement that every clause was captured.
All 83 cited selectors resolved to in-prefix source bytes with
matching EN and ES digests.

| World | Pre-incident pairs | Referenced | Unreferenced | Entity nodes | Claims |
| --- | ---: | ---: | ---: | ---: | ---: |
| Meridian | 38 | 27 | 11 | 16 | 40 |
| Larkspur | 37 | 27 | 10 | 19 | 48 |
| Harborlight | 36 | 29 | 7 | 19 | 49 |
| Total | 111 | 83 | 28 | 54 | 137 |

Every completely unreferenced pair is listed below. Source references
are to the cold-history file. “Partial duplicate” means another
cited source captures part of the fact. These observations are not all
equally important to the opening decision.

| World | Unreferenced row | Disposition |
| --- | --- | --- |
| Meridian | [62](../../design/belief_extractor_world_histories.md#L62) | Historical plan and conditional filter. Finished work is represented. |
| Meridian | [63](../../design/belief_extractor_world_histories.md#L63) | Conditional handoff, missing typed responsibilities. |
| Meridian | [65](../../design/belief_extractor_world_histories.md#L65) | Uploaded evidence, review request and uncertainty. Retain as historical context without diagnosing the jump. |
| Meridian | [69](../../design/belief_extractor_world_histories.md#L69) | Requested customer acceptance and invoice then open. Later closure is represented. |
| Meridian | [72](../../design/belief_extractor_world_histories.md#L72) | Closure recap partly duplicates existing outcome; adds the no-video review policy. |
| Meridian | [79](../../design/belief_extractor_world_histories.md#L79) | Adler call-to-ticket handoff and explicit no part replacement. |
| Meridian | [81](../../design/belief_extractor_world_histories.md#L81) | Offered Wednesday slot with floor approval pending. |
| Meridian | [83](../../design/belief_extractor_world_histories.md#L83) | Reported Thursday approval and requested test acceptance. Preserve source attribution. |
| Meridian | [84](../../design/belief_extractor_world_histories.md#L84) | Customer impression cannot replace technical evidence; closeout handoff rule. |
| Meridian | [86](../../design/belief_extractor_world_histories.md#L86) | Fresh written access for each visit; current gate. |
| Meridian | [87](../../design/belief_extractor_world_histories.md#L87) | Open-versus-finished queue and opening-risk email instruction; do not globalize the queue-specific instruction. |
| Larkspur | [117](../../design/belief_extractor_world_histories.md#L117) | Distinct historical stock and job-sheet rule. No assignment to the launch batch. |
| Larkspur | [125](../../design/belief_extractor_world_histories.md#L125) | Stale tentative press estimate and intended callback. Historical context only, no opening readiness. |
| Larkspur | [129](../../design/belief_extractor_world_histories.md#L129) | Named proposed L-5 pickup; no approval authority. |
| Larkspur | [130](../../design/belief_extractor_world_histories.md#L130) | Reported Ana pickup confirmation and launch date absent at that cut. |
| Larkspur | [132](../../design/belief_extractor_world_histories.md#L132) | Partial duplicate of first-sheet handoff; adds before-packing sequence. |
| Larkspur | [139](../../design/belief_extractor_world_histories.md#L139) | Change, traceability and production hold pending a buyer reply. |
| Larkspur | [141](../../design/belief_extractor_world_histories.md#L141) | Corrected legal line and approval still pending at this earlier checkpoint. |
| Larkspur | [146](../../design/belief_extractor_world_histories.md#L146) | Physical stock/lot check and Lena's review step supplement Mateo's generic criterion. |
| Larkspur | [147](../../design/belief_extractor_world_histories.md#L147) | Reported missing Cedar contact. Proof/contact rule represented by a later note. Do not equate “next shipment” to L-8 solely from the earlier row. |
| Larkspur | [148](../../design/belief_extractor_world_histories.md#L148) | June-v2 recap duplicates direct buyer evidence; explicitly bars cross-customer transfer and distinguishes approvals and booking. |
| Harborlight | [175](../../design/belief_extractor_world_histories.md#L175) | Planned permit-to-building verification before booking; equipment serial does not identify address. |
| Harborlight | [184](../../design/belief_extractor_world_histories.md#L184) | Tentative prior C-6 offer and pending partner agreement. |
| Harborlight | [190](../../design/belief_extractor_world_histories.md#L190) | Serial/photos logged and equipment left unpowered pending inspection. |
| Harborlight | [198](../../design/belief_extractor_world_histories.md#L198) | W-4-first priority, separate W-9 list and tentative access windows. |
| Harborlight | [202](../../design/belief_extractor_world_histories.md#L202) | Alex checked equipment, waits for access confirmation, explicitly did not accept a W-9 date. |
| Harborlight | [204](../../design/belief_extractor_world_histories.md#L204) | Daniela must confirm access before holding a crew; unclear permit scope escalates to Rosa. |
| Harborlight | [206](../../design/belief_extractor_world_histories.md#L206) | Ordered work stages and per-building ticket rule. |

## Architecture And Feasibility

The three cuts, their directed claims and their negative matchers remain
mechanically usable. A source-owned correction can repair the graph via
existing fixture forms and approved authoring rules. Preserving
reported origins and temporal changes is needed before semantic scorer
implementation. No assumed production capability closes a coverage gap.

## Failure, Security, And Operations

False precision, implicit authorization, occurrence transfer,
copy double-counting and inclusion of an unplaced report all warrant
specific negative controls. The corrected existing graph properly
leaves Brooks's Thursday rumor unbound and keeps the foreign Alex
out. Later incidents, author-private motives, outcomes never
delivered, unqualified staff codes and duplicate context are valid
exclusions.

## Verification And Evidence Maturity

The three independent world audits compared both language realizations.
The coordinator verified all ordered pre-cut source references and both
hashes, checked structural counts from the actual JSON, and reran the
exact documented preflight. It still accepted the authored assets and
rejected its eight predeclared mutations. The graph claims are marked
19 eligible, 2 qualified-review, 113 current-pack gaps and 3 contextual.
Those are authoring labels. Actual model or product admission was not
run.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Unsupported precision or provenance is treated as truth | Semantic score uses graph target as written | Correct model can be penalized; advisor can overstate certainty | Normalize under evidenced time, scope and attribution | Needs fixture correction | Confirmed |
| Relevant words hide only in full-message citations | Structured graph renderer or scorer ignores unstated field | Correct field accepted as extra or decision evidence omitted | Add scoped history and typed current gates | Needs corpus authoring | Confirmed |
| Citation count is mistaken for coverage | Review sees known IDs or positive hashes | Coverage inflated | Check both directions at the claim/field level | Current report has no runtime coverage claim | Documented |

## Rejected Or Consolidated Findings

No product P1/P2 defect was demonstrated. Claims derivable from a
different earlier source are provenance repairs, not unsupported world
facts. The 28 unused deliveries include partial duplicates and stale
context. The confirmed coverage gaps are the substantive facts and
states itemized here, including fields omitted from cited notes. The
approved earlier scope-closure fix for the Harborlight prior-source
ablation was preserved and was not reopened.

## Required Changes Before Approval

For use as a semantic reconstruction target, correct the overclaims,
link additional eligible source clauses where needed, and add or
explicitly exclude each material missing history field. Prioritize
decision gates and actor attribution. Run a fresh targeted review
and validate semantic positive/negative scorer behavior under the
exact new source cut. This read-only review hands these determinate
changes to subsequent design authoring.

## Non-Blocking Follow-Ups

Retain incidental observations, routine duplicates and unresolved
context according to the declared slice. Defer full replay, admission
and model evidence to their existing implementation work.

## Final Outcome

Changes required for semantic use as reconstruction gold under the
targeted scope. This result makes no whole-design approval claim.

## Review Limitations

No provider, extractor replay or downstream decision run was needed to
compare authored claims with the authored source history. The review
establishes fixture meaning, provenance and coverage limits. The
observed match to a source does not establish present product support.
