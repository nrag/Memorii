# Design Review: Numeric belief-world jury cases

## Review Metadata

- Review ID: 2026-12-09-numeric-case-quality
- Review mode: full corpus review, delivery fidelity 1
- Review outcome: Changes required
- Design path: [Model juries for belief world evaluations](../../design/belief_world_jury.md)
- Design baseline: SHA-256 `694db9704e445f89f2614a6b81503c011a221f8c6522cfa9869f90ca537a117d`
- Implementation baseline: `extraction_evals`, base `51d6daeb74817d3cb762fec2a2aca74368eb96ab`, with a dirty-tree [input manifest](/tmp/world-jury-eval-review.QzzjRj/SHA256SUMS) at SHA-256 `18ff7ea3b8abbadeb7002f97c0e47c8b6c0c38936fa07e10b98592959986ed7d`
- Review date: 2026-12-09
- Reviewers: specification auditor for all training cases, correctness reviewer for all held-out cases, test reviewer for both matrices and routes, and coordinator for independent checks and reconciliation
- Included scope: all 52 numeric training rows, all 36 held-out rows, 592 reference labels, both numeric prompt packs, and the fixture routes
- Excluded scope: live evaluation, calibration, Memorii release qualification, and changes to canonical design, code, prompts, or case files

## Executive Assessment

The corpus is useful for diagnosing how the jury grades authored answers. It includes meaningful failures in ownership, time, provenance, and action decisions. Both joint splits defeat an evidence-blind constant-grade baseline in every dimension and language. Reference inconsistencies prevent treating the current scores as a reliable pass/fail gate. Repeated case structures limit how far the scores generalize. The existing three-world replay remains the separate evaluation for actual graph reconstruction and incremental extractor behavior.

## Governing Sources

- [World jury design](../../design/belief_world_jury.md) defines the eight dimensions, exact source binding, standalone reference labels, and separate fixture selection.
- [World evaluation design](../../design/belief_extractor_world_evals.md) defines authored truth, the visible evidence cut, independent expectations, replay, and incremental state observations.
- [Numeric implementation WorkPlan](../../work/belief-world-jury/numeric-scoring.implementation.plan.md) records the Level 1 purpose, the 4.5 reference agreement gate, and the approved train/test split.
- The frozen jury runner and rubric anchors supply the exact mechanics used in this review. Repository-wide product trust and evidence boundaries apply through AGENTS.md and the governing specifications.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| One integrated answer exercises all eight dimensions | Jury design and user decision | Complete | Each joint localized row has one shared visible history, one candidate, and exactly one reference per dimension | Audited 72 joint rows and 576 references | Satisfied structurally |
| Reference grades track evidence and numeric anchors | Jury design and numeric prompt pack | Partial | Independently defensible labels for substantive claims, omissions, and critical negative outcomes | Semantic source-to-answer review across both splits | DREV-001 |
| Scenarios vary the mechanisms a judge must understand | User requirement to limit tuning overfit and world design | Partial | High, partial, and low scores across dimensions and meaningful contrasts across history shapes | Distribution, evidence format, and independent case audits | DREV-002 |
| EN/ES comparisons control non-language differences where claimed | Numeric WorkPlan and bilingual evaluation intent | Partial | Matched evidence and candidate behavior for a language-only comparison | Pair-level audit across all cases | DREV-003 |
| Holdout families and grading references stay out of prompt tuning | User decision and jury design | Complete for reviewed files | Whole families kept in one split, no exact source, candidate, or worked-example reuse, labels outside judge request | Digest and disjointness checks and request-path inspection | Satisfied for reviewed snapshot |
| Citation proof tests the distinction between fidelity and entailment | Numeric citation rubric and exact citation contract | Partial as gate evidence | Preserve source-bound verbatim checks and account for relevance when interpreting agreement | Paired in-process validation probes against a frozen training case | DREV-004 |
| Authored responses and real world replay evidence have explicit roles | Both eval designs | Complete | Claims tied to the route that produces the response under evaluation | Read the fixture and saved-world entrypoints | Satisfied for the scope of this report |

## Contract And Evidence Boundaries

The joint CLI reads a declared split, checks family and exact normalized source overlap for the test route, and loads the detached reference file against the fixture digest and exact case keys. The judge receives the dimension, candidate, and visible evidence. Labels attach only while aggregating the responses. Numeric references and worked examples have distinct owners in the request. The strict vote boundary checks exact quotes and source IDs. This review introduces no executable names or product changes.

| Split | Single-dimension localized rows | Joint families | Joint English rows | Joint Spanish rows | Reference grades |
| --- | ---: | ---: | ---: | ---: | ---: |
| Training | 16 | 18 | 18 | 18 | 304 |
| Held-out test | 0 | 18 | 18 | 18 | 288 |

The added records match their authoring batches exactly. Fifteen new families and 30 localized rows went into each split. Each held-out language has the same count. The training split is larger overall because it also contains the eight bilingual single-dimension pairs.

## Confirmed Findings

### DREV-001: Some reference grades contradict the source and rubric

- Product priority: Not applicable.
- Approval disposition: changes_required.
- Remediation eligibility: contract_conformance_action.
- Confidence: high.
- Finding type: evaluation reference correctness, quality tier.
- Affected scenario and prevalence evidence: Three training families (six localized rows) have concrete label or rationale conflicts. The independent held-out review flagged 18 rows across nine families for adjudication. The held-out count includes competing defensible anchor interpretations as well as factual rationale mismatches.
- Design location: [Training reference labels](../../../evals/source_extraction/belief_worlds/jury_joint_training_labels.json) and the material-coverage, relationship, temporal, and incremental-update anchors.
- Governing source or requirement: The stored material-coverage rubric says a consequential false assertion takes precedence over correct details. Score 4 requires applicable operative duties and limits. Incremental-update score 0 explicitly covers required history destruction.
- Expected behavior: When an operative retention requirement applies, the label rationale explicitly accounts for a contrary instruction and maps its materiality to the stated anchor.
- Design behavior: Coffee C-14 earns 4 for material coverage in both languages. The rationale treats an omitted return tote as the only missing detail, although the candidate directs deletion of the prior 96 entry and CR4 explicitly requires retention. The incremental-update label correctly gives 0 for that same instruction. The library handover rationale describes an explicit deletion as missing retention. Glassacre gives full relationship credit when the candidate expands authority to confirm a handover into authority to perform it. Held-out questions include materiality and scope ambiguities, false uncited claims, and rationale assertions that exceed what the candidate says.
- Evidence: Training source CR4 and its candidate, and the reference rows beginning at lines 1158 and 1194. The comparable Spanish bicycle answer receives 0 for material coverage after directing destructive history deletion. The coordinator also independently verified a held-out example with full temporal credit and an explanation that credits a report time absent from both localized candidates. Evidence indices and severity caveats are recorded in the review receipts.
- Impact: An exact adherence metric can penalize a judge for following the written rubric and reward one that agrees with an erroneous label.
- Root invariant or contract boundary: Each reference must reconcile the candidate's material claims and actions with visible source evidence and the exact dimension anchor.
- Equivalence class and adjacent bypasses inspected: Explicit contrary instructions, real omissions, unsafe approval, unsupported referent merges, duplicate reports, and nearby mostly-correct cases in both languages.
- Positive behavior that must remain valid: Credit the correct revised quantity or scoped proposal under its own dimension. Keep history preservation, faithful timing, and incident decision as independently scored dimensions.
- Recommended invariant-level resolution: Independently regrade flagged labels from source and anchors before reading their proposed gold. Reconcile parallel mistake classes, attachment requirements, and critical flags across both languages. Preserve the exact citation rule and score threshold.
- Verification needed: A second reader can tie every changed label to the relevant source and anchor, and the final cross-case grade rationale explains genuine distinctions.
- Evidence maturity affected: The matrix is locally verified. Semantic reference agreement remains incomplete.

### DREV-002: Joint cases repeat one reasoning structure

- Product priority: Not applicable.
- Approval disposition: follow_up.
- Remediation eligibility: evidence_action.
- Confidence: high.
- Finding type: evaluation coverage, quality tier.
- Affected scenario and prevalence evidence: Fifteen of 18 held-out families use the same six-record functional ordering. Similar correction, source dispute, and decision cues recur through the training cases.
- Design location: [Joint scenario acceptance](../../design/belief_world_jury.md#joint-scenarios) and the two frozen scenario files.
- Governing source or requirement: The joint corpus should diagnose the eight dimensions under multiple independent conditions and preserve a meaningful held-out assessment.
- Expected behavior: Strong scores survive changes in evidence ordering, type and number of sources, action shape, and which dimension contains a defect.
- Design behavior: New business settings vary, while much of the case construction repeats recurring evidence roles in a stable order. Every family supplies one candidate for its history, so there is no matched within-history contrast in which only a selected claim, citation, or update changes.
- Evidence: The independent held-out audit covered all 36 localized cases. The source cardinality check finds 15 six-record families and three nine-record families in test. The contrast gap is visible in both fixtures. Every joint dimension-language stratum still defeats constant scoring. Grade variety is uneven at individual anchors, such as the absence of joint training score 1 for relationships and scores 1, 2, and 4 for contradiction.
- Impact: A successful judge can exploit regular evidence positions or candidate conventions. A score change cannot always be attributed to the specific skill the case was intended to test.
- Root invariant or contract boundary: Domain independence and behavioral independence are distinct.
- Equivalence class and adjacent bypasses inspected: Source count and ordering, answer form, score variety, family and candidate reuse, repeated condition and decision structures, and matched contrasts.
- Positive behavior that must remain valid: Retain the integrated candidate across all eight dimensions, both safe and unsafe action cases, and the existing independent families as useful diagnostics.
- Recommended invariant-level resolution: Add a small set of same-history candidate contrasts and fresh alternate evidence shapes. Keep the held-out additions and any remediation authored independently of prompt tuning.
- Verification needed: Contrast pairs change the relevant grade without requiring changes to unrelated grades. Aggregate checks identify varied evidence structures in each partition.
- Evidence maturity affected: Joint testing is locally verified as a diagnostic. Generalization from the diagnostic remains unverified.

### DREV-003: Some EN and ES training comparisons change task difficulty

- Product priority: Not applicable.
- Approval disposition: changes_required.
- Remediation eligibility: contract_conformance_action.
- Confidence: high.
- Finding type: bilingual comparison validity, quality tier.
- Affected scenario and prevalence evidence: The three original joint training families have 19 different scores across their 24 paired dimension cells. One of eight core pairs also differs by design. The newer 15 training families match scores and critical flags. The held-out review found seven pairs with bounded differences in deadline phrasing, with no grade change established for their current decisions.
- Design location: Legacy joint training variants and the core relationship semantics pair.
- Governing source or requirement: Paired language comparisons need equivalent factual obligations, candidate decisions, and grading difficulty.
- Expected behavior: Pair-matched metrics hold scenario and candidate behavior fixed. Independent localized cases are identified as broader language coverage.
- Design behavior: For example, the English bicycle candidate authorizes immediate release, while the Spanish candidate correctly withholds release and separately destroys a history entry.
- Evidence: Joint training references and both bicycle candidates. Cross-locale verification counted 19 grade and eight critical-flag differences across the 144 joint grade pairs. One core discrepancy matches a genuine difference in attribution.
- Impact: A pooled EN/ES gap can represent case construction even when judges perform equally well on matched behavior.
- Root invariant or contract boundary: The same family name and balanced row counts do not establish case equivalence.
- Equivalence class and adjacent bypasses inspected: Matched new training cases, nonparallel legacy cases, core semantic wording differences, and independent held-out translation audit.
- Positive behavior that must remain valid: Preserve difficult natural language variants as diagnostics and keep both realizations of a family together.
- Recommended invariant-level resolution: Separate genuinely parallel cases in language-effect reporting or supply equivalent counterparts for the old variants.
- Verification needed: Blind bilingual adjudication of meaning, evidence, and expected decision before treating a pair as a language control.
- Evidence maturity affected: Numerical balance is locally verified. An unqualified language effect is unsupported.

### DREV-004: A valid judge citation can be irrelevant to its reason

- Product priority: Not applicable.
- Approval disposition: follow_up.
- Remediation eligibility: record_only.
- Confidence: high.
- Finding type: interpretation of scoring evidence, quality tier.
- Affected scenario and prevalence evidence: Every valid numeric vote must have some exact quotation. The exact-quote check alone does not establish support for the asserted grade.
- Design location: `jury.py` near `_evidence_errors` and the numeric citation rubric.
- Governing source or requirement: The jury asks the judge to cite the material source clause, including the clause that establishes an omission. The programmatic check enforces a literal source span.
- Expected behavior: Distinguish a structurally valid quote from evidence that actually substantiates the reason.
- Design behavior: A vote correctly identifying the omitted Ember quarantine passes the quote check either with the operative quarantine clause or with the irrelevant literal orange-label line. A fabricated purple-label line is rejected.
- Evidence: Coordinator applied the same exact-quote guard to three constructed vote records for the frozen training row. No judge was called.
- Impact: Valid vote counts demonstrate source binding. Some approved vote reasons may still lack supporting evidence.
- Root invariant or contract boundary: Exact substring integrity and semantic entailment are distinct.
- Equivalence class and adjacent bypasses inspected: Relevant and irrelevant exact quotes, fabricated quote and source binding, candidate citation grading and judge citation checks.
- Positive behavior that must remain valid: Reject fabricated and foreign quotes and preserve the exact source ID requirement.
- Recommended invariant-level resolution: Audit a bounded sample of judge reasons for evidentiary support when the jury is used as gate evidence.
- Verification needed: Score relevance independently on known relevant and irrelevant literal citations.
- Evidence maturity affected: Literal validation is locally verified. Semantic support for actual grades is unmeasured.

## Requirements Coverage

The reference files bind every active row exactly once for every selected dimension. Joint train and held-out each cover grades 0 through 5 across the corpus. The 16 single-dimension rows are useful focused controls, with one observation for each dimension and language. One integer-grade deviation in such a stratum already fails the 4.5 agreement floor. Broader reliability should be read from the separate joint evidence.

The training semantic pass accounted for all 52 rows and 304 grades. The held-out pass accounted for 36 rows and 288 grades. Its row dispositions are 14 supported, four supported with localization notes, and 18 needing adjudication. A flagged row may contain a single disputed label among eight.

The fixture labels are all numeric. The strict coverage gate tests agreement on assessable cases. The documented null outcome for genuinely unassessable evidence has no positive reference in this corpus.

## Architecture And Feasibility

`train --grading numeric` combines the single-dimension core with the joint training fixture. The explicit joint test route requires a separate numeric reference and checks disjointness with the canonical joint training input. The actual saved-world score route binds a report to its catalog and projects dimension-specific payloads. The joint corpus consists of authored histories and answers. Runtime graph reconstruction, per-delivery evidence, and end-to-end decision behavior are measured by the separate world path.

## Failure, Security, And Operations

Expected grades and rationales belong to a detached file. Fixture digest or case-set mismatch fails reference loading. The 4.5 floor is applied to five minus mean absolute grading error. The gate also requires complete scores and rejects critical overgrading. Missing replies, abstention, and invalid evidence remain visible. The review preserved held-out confidentiality by keeping identifying case-level evidence in a restricted reviewer receipt.

## Verification And Evidence Maturity

The matrix was verified from the frozen bytes. All 21 hashes matched their snapshot. All 88 localized rows and 592 labels were accounted for. There is zero exact normalized source, family, or candidate overlap between train and held-out and no exact held-out source duplication in the two active numeric prompt packs. This is structural evidence. The best possible constant grade chosen independently for every language and dimension still misses the 0.5 MAE limit in every joint stratum. Training minima range from 1.111 to 1.889 MAE. Held-out minima range from 1.111 to 1.500 MAE. This is a negative-control calculation against references, with no provider judging.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Misleading agreement | Reference contradicts the source | Scores reward an incorrect judgment | Independent adjudication before freezing | Reasonable readers can still differ at adjacent anchors | Open |
| Template shortcuts | Repeated evidence order and decision shapes | Held-out result overstates transfer | Matched contrast cases and structurally fresh cases | Small Level 1 dataset | Open |
| Confounded EN/ES trend | Legacy bilingual realizations differ in candidate quality | Language scores mix multiple effects | Report the matched subset separately | Translation differences need semantic review | Open |
| Structurally valid but irrelevant quote | Judge chooses an incidental source span | Valid score appears supported | Review semantic support on selected votes | Exact validator remains intentionally narrow | Follow-up |

## Rejected Or Consolidated Findings

Complete grade variation and critical labels in both joint splits make constant grading an inadequate baseline. Exact source and candidate separation was verified. Patterned evidence roles are a coverage concern. The findings apply to the local development evidence.

The two semantic auditors' reference and locale issues were consolidated into DREV-001 and DREV-003. The test review's ranking and case-shape observations were consolidated into DREV-002 and the coverage notes. Its citation finding was independently reproduced and retained as DREV-004. Adjacent grades that fit the anchors remain adjudication questions. Overt label and rationale contradictions are confirmed material defects in gate evidence.

## Required Changes Before Approval

Adjudicate incorrect reference grades and critical classifications before using numeric agreement as a gate. Identify the paired bilingual subset before interpreting a language gap. Keep the review of held-out labels independent of prompt tuning. The [proposed remediation WorkPlan](../../work/belief-world-jury/case-quality-remediation.design.plan.md) carries these findings to a new review baseline.

## Non-Blocking Follow-Ups

Add meaningful within-history and cross-history controls to strengthen generalization evidence. For a gate decision based on live grades, sample judge reasons for semantic citation support. For a claim about extraction or graph reconstruction, use a saved-world evaluation of actual outputs.

## Final Outcome

Changes required for dependable jury gate evidence. The corpus provides a useful development suite. The review does not authorize prompt or fixture edits and does not imply production readiness.

## Review Limitations

No live providers, training eval, validation, held-out eval, or calibration ran. Reference quality reflects source and rubric review. This did not establish empirical judge accuracy or real-world generalization. The independently authored held-out evidence is summarized without exposing individual examples or labels.
