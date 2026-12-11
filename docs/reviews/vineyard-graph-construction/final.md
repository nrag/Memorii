# Design Review: Constructing a graph from cited conversation

## Review Metadata

- Review ID: final
- Review mode: fresh full review followed by bounded conformance delta
- Review outcome: Approved at Level 1
- Design path: [Vineyard graph construction](../../design/vineyard_graph_construction.md)
- Design baseline: `132d6131209ebf8d48d42d414e066841a755e84007b2635c33e9d54a1a012c99` (SHA-256)
- Failure inventory baseline: `08f6ed03c1183cc9492b48940d0cb7a325935900ac0783af3842d5b0a29aa25f` (SHA-256)
- Implementation baseline: `ab1fd1fd6e85d512dd3ef75fa09f6867f722295c`
- Review date: 2026-12-10
- Reviewers: vineyard_spec_auditor, vineyard_correctness_reviewer, vineyard_test_reviewer
- Included scope: direct-class in-memory replay and graph construction proposal, Vineyard evidence, three alternatives, validation
- Excluded scope: implementation, deployed storage, agents, release and other-world execution
- Budget: two full independent passes and one bounded conformance delta

## Executive Assessment

The fresh full cohort reviewed the revised design and independently reconstructed its requirements. All confirmed initial findings are closed at design scope. No remaining validated P1 or P2 design defect was found. The live provider and Stanza reports establish the prior baseline. The revised behavior is specified and needs separate implementation verification.

## Governing Sources

- Root AGENTS.md and .agents/PLANS.md, including Level 1 fidelity and identity hygiene.
- Memorii specification, storage details and event model.
- Entity extraction pipeline, conversation qualification, and world eval contracts.
- Pinned authored sources, expected graph, baseline code and reports from the failure inventory.

## Independently Reconstructed Requirements

| Requirement | Source | Design coverage | Acceptance criteria | Verification | Status |
| --- | --- | --- | --- | --- | --- |
| Unchanged scoped source and documented opening and branches | World-eval design and user | Matched prefix and all labeled rows | Source identity and literal provenance | Report and source digests compared | Observed |
| Independent typed graph authority and candidate context | Extractor and qualification designs | Exact promotion and contextual read boundaries | No unauthorized joins, writes or facts, retain useful reports | Controlled and native contrasts | Specified |
| Temporal history and exact scoped clearance | Booking and release records and fixed reference | Historical/current views, applicability, partials | Correct predecessor, B-23, strict release and no false-ready | Exact signed and retry contrast | Baseline reproduced, revised proof pending |
| Stage-aware scoring with unknown controls | Qualification design and adjudicated evidence | Fixed denominators and explicit views and floors | No vacuous pass or conflation of intended views | Mutation and replay independent of qualification | Specified |
| Three distinct remedies and traced failure causes | User | Covered, with chosen architecture and tradeoffs | Every failure family mapped | Auditor notes and canonical documentation | Reviewed |

## Contract And Evidence Boundaries

The exact prototype entrypoints and proposed handoff are recorded in the design
and entrypoint analysis. Source authorization, scoped context reads, identity
promotion, replay admission, and the evaluator have distinct owners. Runtime
outputs cannot consume the oracle or acquire permission from provider agreement.
No persistence change or release approval is claimed.

## Confirmed Findings

No open findings. Earlier reviews are retained in the [initial report](initial.md) and the [revised report](revised.md).

| Initial finding | Closure in the revised design |
| --- | --- |
| DREV-001 | Requires the cited conditional offer and deadline, applicable rule and Ellis routing, and two cut-time conditions with distinct pending/insufficient outcomes. |
| DREV-002 | Authorizes the signed release only for the uniquely applicable delivery at the exact cut and group including both proven conditions. |
| DREV-003 | Separates branch watermark, immutable receipt retries, original corroborator and effective time. Protects historical and current views. |
| DREV-004 | Defines the closed B-23 heading and roles, two observed scoped actors, and independent badge/account enrollment boundary. |
| DREV-005 | Defines independent evidence axes, original receipts, per-lineage equivalences, forbidden effects and seven known-state floors. |
| DREV-006 | Defines separate source grant, prior prefix membership, warm-return checks, and per-quote origin versus forwarder. |
| DREV-007 | Names the field-aware eval gate extension and report field mutations, with genuine identities and typed traceability positives. |
| DREV-008 | Every lane independently verified that duplicate ingress stays idempotent and separately authorized fresh-view reassessment can admit only eligible withheld work at the current cut. Earlier reads, the original receipt and the dispatch count stay stable. |

## Requirements Coverage

All 24 entity, 27 relationship, 38 fact, five belief, seven unknown and
two branch rows were mapped against identical saved live and Stanza inputs.
The baseline relation score is distinguished from the three proved revision
meanings and two partial links. The design retains independent full and
first-slice scores and explicitly labels deferred and unscored behavior.

## Architecture And Feasibility

The source-attributed evidence proposal reuses the read-only direct extractor,
scoped entity reader and authorized replay consumer. Scoped current grants,
typed graph witness checks, lineage, and deterministic bounded context are
specified. The initial review independently reproduced two defects on the
existing code. No additional model call was required for those checks.

## Failure, Security, And Operations

Scope, origin, known time and role validation remain required on reads and
effects. Exact source redelivery, mistaken delivery applicability and
contextual inference are explicitly addressed. Late or partial context
fails closed for dependent factual effects.

## Verification And Evidence Maturity

Saved report equivalence and controlled baseline probes were locally
reproduced. Requirements for the proposed profile, event and observation
views and scorer are specified only. The technical reviewer considered
runtime feasibility and the test reviewer cross-checked legacy comparator
mutations and report/source digests.

## Risk Register

| Risk | Trigger | Impact | Mitigation | Residual risk | Status |
| --- | --- | --- | --- | --- | --- |
| Low recall on broader conversation | Unrecognized discourse beyond bounded families | More withheld authoritative facts | Keep source-attributed evidence and stage-level scoring | New proof families still needed | Follow-up |
| Reviewer confusion from legacy scores | Equivalent history or partially represented facts | Incorrect conclusion about graph construction | Preserve denominators and separate exact intended views | Legacy reports keep old numbers for comparison | Tracked |
| Overgeneralization beyond Vineyard | Second business or wider language corpus | Unknown recall and performance | Controlled unrelated business and real EN/ES trials before transfer | Other worlds still need independent definition and validation | Deferred |

## Rejected Or Consolidated Findings

The specification and test findings for scorer shape are one conformance
family. Identity coverage is also consolidated. B-23 was raised as P2 by
correctness. Its required effect is explicit in the candidate already and
the unresolved design content was the exact date/role proof contract. The
current implementation failure is retained in the evidence inventory and
the proposed design defect is treated as determinable conformance.
No additional general product migration and no external authority decision
are required at the selected fidelity.

## Required Changes Before Approval

None at the reviewed Level 1 design scope.

## Non-Blocking Follow-Ups

Prototype and score broader business facts, derived summaries and new worlds
after the defined Vineyard slice. Production integration, storage and CI
evidence are outside the current approval.

## Final Outcome

Approved at Level 1. No unresolved validated P1 or P2 design defect under the recorded scope and evidence.

## Review Limitations

The preserved original captures provide historical traces, not all raw
provider payloads. The exact baseline probes did not use live provider calls.
Registry and grader verification for the new design requires implementation.
