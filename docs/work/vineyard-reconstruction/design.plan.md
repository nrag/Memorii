# Vineyard reconstruction design

- Work ID: vineyard-reconstruction
- Work type: design
- Delivery fidelity: 1 (direct-class learning loop; no deployed writer, production migration, release gates or other worlds)
- Status: complete
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Vineyard graph construction](../vineyard-graph-construction/design.plan.md)
- Related WorkPlans: [Verified implementation baseline](../vineyard-graph-construction/implementation.plan.md)
- Canonical inputs: recovery branch 2577e8248271b558e3bcf4067ca84f72cc8d568b, source/reference/cut/branch/roster in the existing Vineyard fixture, and the 52-row audit
- Expected outputs: [design](../../design/belief_graph_reconstruction.md), [success/failure contract for 52 rows](row-contract.md), [binding preflight](entrypoint-map.md), and a converged review record in this plan

## Objective and Completion Contract

Produce one implementable design so the read-only direct class, replay
consumer, and independent evaluator expose and address extraction,
qualification, and scoring gaps for the 52 currently unscored opening
rows. Keep all original reference rows, exact opening prefix and branch
receipts, and the no-forbidden-effect contract.

Design completion requires a frozen candidate, exhaustive row allocation,
exact entrypoint and authority mapping, evidence for the discriminating
baseline probes, a requirement-to-evidence matrix and a reconciled
three-role review of the final unchanged candidate. No validated P1/P2
or determinate contract-conformance blocker may remain. The active work type
is design. New implementation, production/full suite gates and live
provider comparison require a separate implementation WorkPlan.

## Scope and Constraints

Included: fixed Vineyard history and its two branches, both existing
producer routes, the replay and scorer boundary, and independent synthetic
EN/ES contrasts for scope and generality. Excluded: other worlds, Hermes,
jury calls, release workflow, storage and deployed API changes. The extractor
stays read-only. Authority, scope, literal source checks and existing
approval/retry rules remain enforceable at every stage. Runtime rules and
grader are independently authored and have separate selection inputs.
Unknowns require positive known-state floors. Deficient source authority
remains visible even when the correct runtime action is to withhold.

## Sources of Truth

Use the root spec, storage and event contracts, and implementation rules.
Relevant design authorities: [entity extraction](../../design/entity_extraction_pipeline.md),
[qualification](../../design/conversation_graph_qualification.md),
[incident graphs](../../design/belief_extractor_incident_graphs.md),
[world evals](../../design/belief_extractor_world_evals.md),
[prior Vineyard construction](../../design/vineyard_graph_construction.md),
and [prompt contracts](../../design/prompt_contracts.md). The separate
[baseline error inventory](../vineyard-graph-construction/failure-analysis.md)
and subsequent saved-report audit are descriptive evidence.

## Current State and Assumptions

The previous policy shipped only in the evaluation composition. The
preflight found one shared direct-class session factory and no deployed
constructor for this extractor; deployment is excluded and therefore no
default or optional bypass is allowed to stand in for it. An unchanged
authored gold row can be stronger than what the defined host attestations
authorize. No authority is to be added to Vineyard by translating gold into
fixture permissions. Scope-grant and stable identity absent cases get
safe-withhold verdicts and separately verified authorized synthetic
positives. The exact future strict-match count is intentionally measured,
not predeclared as a live quality claim.

## Milestones or Experiments

| Step | Design output |
| --- | --- |
| Boundary and baseline | Pin source, inspect saved reports and map the existing composition and absent authorities. |
| Row and verifier design | Allocate all 52 rows to closed statement families, required graph comparators and admissible evidence. Capture two extra unknown floors separately. |
| Candidate and review | Run structural/source probes, freeze artifacts, collect spec/correctness/test findings and reconcile the candidate. |

## Requirement-to-Evidence and Failure Matrix

| Requirement | Controlled proof for implementation | Discriminating failure and boundary siblings |
| --- | --- | --- |
| RECON-1 | Direct replay records exact witness roles and terminal outcomes for a present candidate, no candidate, invalid anchor, unsupported meaning, unresolved key, policy refusal, admitted effect and absent/offline stage. Both producers use their actual dispatch/outcome bounds. | Wrong anchor, repeated text at a different offset, missing trace, expired/uncertain dispatch, or dependency lost at a later stage must produce distinct reasons. Production diagnostics do not upgrade a result. |
| RECON-2 | A controlled SDK response and a separately exercised native analyzer on matching EN/ES paraphrases, different keys, numbers and reordered lists. Test a bounded clause with contrast, question, quotation, multi-role conjunction and negation. | Valid abstention, transport uncertainty, exactly the existing three confirmed fallback-eligible failures, denied local analysis and absent pack. Wrong numeric span, foreign quote, token truncation and wrong modality fail even if surface labels match. |
| RECON-3 | Pair positive policy and source key with unchanged current message plus missing, foreign or stale prior. Use an original independently selected authority record and role-key resolution for each family. | Display collision, same name with different issuer, wrong type, wrong family grant, open ID, conflicting comparator role, quoted/forwarded witness or expired snapshot. Distinguish contract version changes and duplicated origins. Reject cross-scope/time/sibling and ambiguous same-type references. No condition as completed and no ownership from custody. |
| RECON-4 | Independent comparator declarations checked for exact cardinality, correct graph vs evidence vs derived views, typed joins and exact citation/roles. Positive sum and difference with actual eligible premise versions. Include old format decode. | Missing/duplicate/unknown row, false direction/polarity/clock/unit, scalar-as-entity, wrong derived premises, and same-name foreign identity fail. F24 fails on a missing/wrong Elena recipient. Removing only ancillary route/departure, bay or booking effect still passes a correctly sourced strict row. Correct unload plus missing signature is missing/partial, and wrong signature is incorrect/partial. |
| RECON-5 | Original 25-delivery prefix and both exact branches through the direct class. Preserve every existing qualified match, history version and evidence check. Use known-floor present/absent and preserve existing visible branch bytes/read proof. | Signed wrong card/asset/day/authority, unpaired condition, stale correction, bare stage, retry of original/corrected message, unauthorized reassessment and concurrent stale snapshot. Complete branch equality checks include history and evidence. Both additional unknown controls need a supported positive floor. A newly permitted keyed effect passes; a sibling with the same predicate and wrong key or witness fails. Expected withholding requires available components and its exact reason; a dropped component, missing trace or incorrect effect fails. |
| RECON-6 | Static dependency/identity tests and row-ledger audit. At least one renamed independent control per proof family with changed values and role/order mutation. Scorer disconnected during extraction. | The report binds the canonical shared prompt, examples and native manifest. Selecting or reverting the direct profile leaves deployed default/digests unchanged. Gold cannot reach runtime selection, keys or rule inputs. Traceability-tag injection into new identifiers and schema fields fails. |

Implementation evidence runs on Python 3.12 (installed/pinned Stanza assets),
first with controlled transport and no provider network. The real Stanza
fallback runs locally with its installed model. A separate live Luna run
is observational evidence with attempt bounds; no global score threshold
is inferred from one world. The release branch and scoring rules are
deterministic gates. A no-op with unavailable analysis cannot pass.

For every new stable field validate the existing identity-hygiene scanner
on relevant file, symbol, discriminator, fixture and generated report
fields. Add coverage for new fields the scanner does not yet see. Reject
M1, M2, M3, C2, R22 and SIA-R22 mutations per added behavioral surface.
Accept BM25, legitimate protocol versions and the scanner's existing actual
compatibility fixtures. No new exceptions or workflow names are needed.
Check replay purity, isolation, duplicate handling, immutable receipt and
prefix fencing, exact quote/privacy caps and deterministic recovery. No
CI gate is triggered by this design operation. Implementation uses existing
Static and Fast Tests plus direct eval verification under its own plan.

## Identity and Change Ledgers

| Surface | Identity and class | Authority and status |
| --- | --- | --- |
| Design and row ledger | belief_graph_reconstruction.md, row-contract.md, entrypoint-map.md (behavioral documentation); design.plan.md (plan) | This design operation, written and reviewed as one candidate. |
| Traceability | RECON requirement values and N/R/F audit coordinates (planning only) | Markdown ledger only; no runtime identities, test names, CLI values, fixture IDs or generated data derived from them. |
| Runtime files and classes | Existing BeliefAwareEntityExtractor, SourceStage, source/qualification proof owners, per-role span binder, EntityBeliefReader and ExtractionResult (behavioral) | Retain boundaries and reuse existing ownership. Any new internal proof/evidence discriminator names the measured, policy, relationship or event behavior. No public type or stored event identity introduced. |
| Evaluation and fixture | Existing Vineyard runner, proof/identity/role and scorer test owners, and original Vineyard files (behavioral); distinct typed comparator input permits descriptive names only | Freeze original corpus and expectations; version supplemental comparator input and report only if the additive reader distinction requires it. No aliases or renamed existing fixtures. |
| Protocol, workflow, release and storage | Existing report format reader (protocol, retained); no new CLI, CI job, public persistent or migration identity | Report identity binds fixture plus comparator, policy+selection and extractor/evaluator and branch receipts. Future report format extension must retain the old reader and be tested independently. |

Changed surface at review: the four design/WorkPlan/evidence documents named
above. No governed code, fixture corpus, gold, checksums or workflow changes.
The future chain is original fixture and independent host authority to
immutable receipt to extractor profile and proof to consumer to replay graph,
with the separate authored comparator and cut producing the report. Pin and
validate the full source/reference/policy/comparator/report versions at the
evaluator. Re-run the changed-surface audit and identity checker when those
future runtime/config fields actually change. The exact composition owner and
arguments are in the [revision-bound preflight](entrypoint-map.md).

## Progress and Evidence Log

- Compared the exact current saved reports with one 25-delivery digest and
  identical learned graphs. Old normalised coverage: 16/89. Latest: 21/89
  strict, another 16 typed evidence matches, and 52 deferred rows.
- Cross-checked 52 unique row coordinates against the frozen report/gold
  and exact membership: 10 entity, 16 relationship, and 26 fact.
- Saved-output/source contrast: the receipt contains both the E-40 unload
  and Elena's 09:07 signature, but each backend admits only the exact
  unloaded_at clause. The current trace has no surviving fleet relationship
  nomination or admission. Permuting “12 here, six there” gives two distinct
  site-owned assignments and the same combined 92. Aggregate equality is
  therefore not evidence of either site-owner allocation. Original question
  branch preserves the full opening graph and signed branch clears the
  scoped release in both saved reports. No new run implied.
- Prior saved inputs: live report e208cb7acc7d9e41b0f760bf72b8dd5144997d7f8c3aa24ae5a46df8be5a8bb6 and Stanza report 0021d3f5097941ef163b0a587672fb9c42194a7fe8243197cdbbad351541831c
  from the graph-construction implementation, evaluator/extractor digest
  937e7d3320d3afed31c9dcc256f79526ea4e7ca0fb897f8cd9f1718838444d01.
  No paid or local model run for this design.
- Current bare Python did not have pytest. This only affected an optional
  baseline test spot check. Saved reports and standard-library discriminating
  probes are the design evidence. Run warning-as-error tests from the pinned
  implementation environment when the proposed code exists.
- Delegation: Spark-like read-only mapper produced entrypoint-map.md from
  2577e824. Coordinator owns the only edits to the design and evidence
  documents. The independent reviewer cohort uses read-only frozen inputs.

## Decision Log

Select attributed evidence plus typed, independently qualified effects.
Reject world-specific regex/data in runtime and a global extra Luna pass.
Use early coverage diagnostics and reusable policy/role/measurement forms.
Keep strict graph, cited, derived and safety verdicts separate. Do not
inject additional Vineyard host authority inferred from authored gold.

## Review Log

The initial cohort inspected the frozen draft on base
2577e8248271b558e3bcf4067ca84f72cc8d568b (design SHA bed71a9a86e2...).
All three reviewers returned their findings before remediation. The
confirmed findings concern determinate conformance, not demonstrated new
runtime defects. Classification for each: Not applicable product priority,
changes_required disposition, contract_conformance_action eligibility.
The coordinator batched the corrections.

| Concern | Result of triage and remediation |
| --- | --- |
| Gold route, bay, booking or recipient semantics inconsistent with scorer contract | Confirmed across spec, correctness and test, with duplicates reconciled. Strict comparisons require the original text recipient, request, location, and unload/signature components. Route, bay and booking assertions may support evidence without being added to the comparison. Re-audited sibling rows. |
| Partial was proposed as a strict verdict | Confirmed by spec. Kept orthogonal strict verdict and representation. Added exact missing/incorrect signature examples and mutation expectations. |
| Existing shared prompt change would alter the deployed contract and rollback surface | Confirmed by correctness. Retained shared prompt/example/transport bytes. Improve source-local nomination in direct extraction. Record canonical digests and profile isolation. |
| Old exact entity count and predicate allowlist could not accept intended additions or verified withholds | Confirmed by test. Expanded report gets required, permitted and default-denied effect expectations independently pinned by cut, exact values, binding and provenance. Branch checks and old comparator semantics remain independently visible. |

Revised candidate SHA-256, same base and changed surfaces:

- belief_graph_reconstruction.md · 8bd8b3298e368d22dcde9675cfd751fc2e24d7f78049e3c819e42d8fc5379a07
- row-contract.md · 7107f10f3b506b258d1a68b0af171b55196ee212f3cebd4d50c16035c70e5a9a
- entrypoint-map.md · db91f1531fbeffee076bd72112eab0457300ecd933217c6ee857a7cb367cd8ac

Final whole-design review inspected the revised frozen candidate above.

| Reviewer | Verdict and reproduced evidence |
| --- | --- |
| spec_auditor | Approved at Level 1. Verified 52 row mappings and ordered citations against the original gold, complete requirement-to-verification mapping and strict verdict type. |
| correctness_reviewer | Approved at Level 1. Verified current direct owner chain, unchanged deployed prompt/profile, exact expanded gate, and isolation and rollback proof requirements. |
| test_reviewer | Approved at Level 1. Independently verified the 89-row denominator, 52 new comparator requirements, five beliefs, seven unknowns, 20 current evidence checks, stage separation and gate contrasts. |

Coordinator closure: both whole-design reviews used frozen bytes. The
same six requirements match both design and verification ledgers. The
final baseline/source checks reproduced exact 10/16/26 membership, the
E-40 clause boundary, fleet allocation ambiguity, and both branch statuses.
All four design documents have valid local references. The existing
identity-hygiene command exited 0 on 2577e824 plus the candidate documents.
No unresolved validated P1/P2 or required conformance finding remains.
No new runtime, CI or provider behavior was claimed.

## Blockers And Limits

No external decision identified. Derived values remain read-only; no rollout
or persistent storage authority is claimed. The authored reference may make
claims stronger than the original authorized evidence. The strict row still
has a verdict and the missing proof remains visible. Live accuracy is
unmeasured for the proposed implementation.

## Next Action

Open a separate implementation WorkPlan for the reviewed direct-class Vineyard design when implementation is requested.

## Outcome And Retrospective

Level 1 design completed at the listed frozen hashes. Runtime code, fixture data, provider prompts, and the measured baseline are unchanged. Implementation and post-change direct-class measurements are separate work.
