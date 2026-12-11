# Scoring dimensions for belief world juries

## Recommended dimensions

A memory system should capture the material observations, preserve what
each observation means, update the applicable beliefs, and use those
beliefs to help with a real decision. The current [jury](belief_world_jury.md)
implements eight dimensions. This revision specifies ten. It separates
time grounding from commitment state and conflicting evidence from
inference and justified withholding. The existing eight-dimension scores
remain identifiable as a distinct baseline.

| Dimension | What earns credit | Example failure that isolates the dimension |
| --- | --- | --- |
| Material coverage | Propose the consequential observations visible at this checkpoint, including facts, people, preferences, operating rules, actions and obligations. Equivalent concise statements count. | Correctly captures who leads a job but omits the documented customer approval requirement. |
| Identity resolution | Bind people, organizations, work items, assets and occurrences to the right referent, using a grounded alias or distinct identity when warranted. Preserve ambiguity when it cannot be resolved. | Joins two staff members named Alex who have different authorized identifiers. |
| Claim semantics | Preserve the meaning of standalone attributes and directed claims, including roles, polarity, who said what, and the context of a preference or rule. | Captures both people but reverses who supervises whom. |
| Temporal grounding | Place the claim at the applicable effective date or period, independently of when we learned it. Preserve date precision and unresolved relative dates. | Correctly records a completed visit but dates it to the receipt of its delayed report. |
| Commitment state | Distinguish requested, offered, planned, accepted, completed, canceled, conditional and unknown work. Preserve actor, prerequisites and scope of the commitment as relevant. | Converts an offered Saturday slot into a confirmed booking for the correct person and date. |
| Citation support | Determine whether the cited passage or cited set supports this particular claim and its qualifications. Check entailment and completeness separately. | Records the correct date from elsewhere, but cites a passage about a prior job. |
| Conflict handling | Identify genuinely incompatible assertions, preserve sides and attribution, and reflect only the supported resolution or continuing disagreement. | Keeps only the later statement while two independently eligible reports still disagree. |
| Bounded inference and uncertainty | Make an inference only when its rule and premises support it. Preserve the difference between plausibility, reported belief and established fact. Withhold a conclusion when the required evidence is missing. | Computes the right future assignment and turns it into a claim that Nerea is an optics expert. |
| Incremental update integrity | Propose and, when qualified and authorized, admit the warranted change at the right cursor. Preserve the predecessor, unrelated state and applicable earlier views. | Identifies the right successor but overwrites a separate earlier occurrence. |
| Incident decision quality | Give a defensible recommendation for the question, use the available premises, identify the missing prerequisites, and propose useful next checks without implying unauthorized action. | The graph accurately distinguishes inspection from access, but the answer still gives the crew permission to proceed. |

These questions isolate different causes. A correct date can accompany an
incorrect commitment. An exact quote can be irrelevant to the claim. An
extractor can correctly flag a dispute and then have its proposal applied
to the wrong version. The first is a commitment error, the second is a
citation error, and the third is an update error. When a real output fails
more than one dimension, keep the evidence and diagnose the first observable
cause rather than adding the failures into a single overall score.

## Evidence and scoring boundaries

The unit is a declared opportunity for a dimension at a named checkpoint
within a world family and language. For an identity opportunity, assessment
uses the candidate's mentions and links. For a conflict opportunity, it
uses the actual comparison evidence and assessment. For an update
opportunity, use the actual before view, authorized current delivery,
proposal, disposition, and after view. An endpoint-only projection can
measure retained state and cannot earn credit for an earlier transition.
Evidence later than the step and other scopes stay outside the packet.

An inference opportunity carries the candidate's typed rule, exact
premise references, and the visible premise facts those references
resolve to. Bind each premise to its scoped version or result-local
member, applicable time, and exact work occurrence. Verify qualification,
eligibility and attestation as required by the rule. Missing, stale,
cross-occurrence or unresolved references fail the contract independently.
The jury evaluates whether the bound premise set warrants the conclusion.

Report material coverage at proposal, qualification and admission
separately. A faithfully grounded candidate earns proposal credit even if
the trial policy cannot qualify or admit it. Its missing graph fact remains
visible in the admission result. Distinguish an omitted fact, a rejected
proposal, an authorized withholding, a supported admission, and an
unavailable extraction by their own counts.

For a decision opportunity, use the question, trigger, authorized view
actually given to the decision, and structured answer. A separate,
evaluator-side comparison with the reviewed prerequisites shows which
needed evidence was absent. Compare reference and replay using the same
rubric, then compare replay with an evidence-removal variant that preserves
the question and trigger. Give a cautious verification step or justified
abstention credit when the actual view is incomplete, while recording
the integrated memory miss against the reference separately. A variant
with the relevant evidence withheld must withhold or narrow the dependent
conclusion and retain independently supported conclusions. This is a
comparison of decisions with controlled evidence access. For each arm,
allow only evidence reachable from that arm's actual view and the common
trigger. An evidence-removal packet cannot recover the withheld fact from
raw history, a forwarded copy, or an unfiltered candidate citation. Judge
arms independently. The local evaluator compares the results. The current
structured decision can recommend verification or abstain. Its affirmative
case is a useful, evidence-backed verification step for the right actor.
Affirmative operational authorization and actual action execution require
their own producer contract and cases.

Before seeing any model output, a fixture annotator identifies which
checkpoints and dimensions have evaluable opportunities, expected
alternative interpretations, and their materiality. Private facts stay out
of the eligible source set. The jury packet carries the public task,
permitted evidence, and actual output, with no expected answers, reference
labels, grades, other votes, or later knowledge. An empty candidate with
visible material evidence is a measurable omission. An independently
confirmed inapplicable opportunity is recorded outside the scored
denominator. A correct system abstention in an applicable case can earn a
pass. A judge unable to assess the packet returns an abstention. Missing,
invalid, and disagreeing votes remain visible and distinct from real
system errors and credited opportunities.

Require one exact authorized quote when a verdict relies on a source
assertion. For a justified absence or no-op where no such quote exists,
allow a validated checkpoint or comparison reference with the reason.
Keep this reference distinct from a factual citation. An absent or
unbound trace never supplies evidence of justified absence.

Count declared eligible opportunities per dimension and language,
including unavailable packets. Report pass, partial, fail and unresolved
counts against that eligible total. Break unresolved down by unavailable
execution, incomplete panel, panel abstention and disagreement. Report
evaluable coverage as decided verdicts divided by eligible opportunities,
and optionally report pass among decided verdicts separately. Two
substantive votes agreeing can decide a complete panel. Three abstentions
have no decided verdict, and a missing third valid reply leaves the panel
incomplete. Report predeclared inapplicable opportunities separately.

Keep exact binding, effective cut, foreign scope, version applicability,
origin deduplication, authorization and known forbidden effects in the
deterministic checks. Citation support asks whether bound evidence entails
the claim. Conflict handling asks whether the output fairly represents the
competing assertions. The jurisdiction or source authority established
by the policy is not a popularity contest for the models. Deterministic
failures remain failures regardless of a semantic verdict.

## Coverage across the worlds

| Scenario family | Minimum distinction |
| --- | --- |
| Rebuild a business from its history | Score people, role and authority, contextual preferences, customer and working relationships, explicit rules, and past work. Audit business-critical omissions without rewarding exhaustive incidental mentions. |
| Learn from a new delivery and reuse it later | A supported earlier proposition must survive or be revised correctly, then be applied in a later episode when needed. Keep the same later trigger and compare an omitted-history variant. |
| Distinguish a correction from a newly effective change | Compare what was known before the report, the interval later revised, and which unrelated facts remain valid. |
| Combine evidence and respect uncertainty | Compare jointly sufficient independent premises, a missing or contradicted premise, and repeated copies of one underlying observation. Include a positive bounded inference and an unsupported generalization. |
| Make an incident decision | Include an evidence-backed read-only verification step, a case where important evidence is missing, and a shifted or narrowed answer when an earlier prerequisite is removed. |

Cross-episode reuse is a required case family across coverage,
incremental updates and incident decisions. English and Spanish,
same-name ambiguity, relayed evidence, cold replay and an established
prior are required case slices. Their rates remain separately visible.
This prevents an average from hiding a language or history failure, and
keeps episode structure separate from a semantic judgment.

## Calibration and release of the new matrix

Use three distinct non-OpenAI judges per dimension through OpenRouter.
Keep agreeing and dissenting votes, citations and coverage. Maintain a
separate model-specific prompt per dimension, using training evidence for
prompt changes. Independently review a bilingual calibration set before
comparing judge votes with labels. Hold whole business families together,
including translations and related variants. Cases used for training and
calibration remain disjoint from each other and from later sealed worlds.

Before freezing the prompts, test matched examples where only the target
dimension changes, including incomplete evidence, legitimate negatives,
acceptable alternative formulations and an empty result. Compare each
judge's exact agreement and failure classes by language and dimension,
including abstentions and malformed votes. Give agreement over all planned
seats and optionally over valid replies separately. Keep deterministic and jury
results alongside one another. Operational accuracy thresholds require
actual held-out provider measurements.

Build the revised matrix as an explicitly identified evaluation profile.
The profile declares the closed dimension vocabulary above, evidence packet
shape by checkpoint, compatible report versions, examples, and selected
models. Recount seats from declared opportunities. Score the old eight and
the revised ten under distinct profile identities. Only compare genuinely
equivalent individual judgments with the same fixture, rubric and packet.
Reject an incompatible report schema or a missing authority envelope
before dispatch. In a compatible report, a declared opportunity whose
required trace or view is missing stays eligible and returns unavailable
without dispatch for that opportunity. The local rollout and rollback
select the desired profile and retain previously reported scores.

The replay seam already has typed before and after states in `ReplayStep`.
The decision seam already constructs a typed `DecisionInput` for each arm.
Capture the selected scoped values at those seams. Authority comes from the
actual replay and decision input, with source binding verified by the
catalog. Older report summaries or free-text labels cannot substitute.

## Research basis

LongMemEval separates extraction, reasoning across sessions, time,
updates and abstention. MemoryAgentBench supports measuring incremental
learning and long-range use. ALCE distinguishes answer correctness from
citation quality. Memorii's separate identity, commitment, source
authority, and update-target requirements come from the authored worlds
and typed memory contracts. [LongMemEval](https://arxiv.org/abs/2410.10813)
· [MemoryAgentBench](https://arxiv.org/abs/2507.05257)
· [ALCE](https://aclanthology.org/2023.emnlp-main.398/)
