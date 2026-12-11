# Qualify explicit conversation facts in world replay

- Work ID: world-conversation-qualification
- Work type: debugging
- Delivery fidelity: 1, direct native class and in-memory replay
- Status: active
- Coordinator: Codex
- Created: 2026-12-10
- Last updated: 2026-12-10
- Parent WorkPlan: [Vineyard replay](vineyard-replay.implementation.plan.md)
- Related WorkPlans: [Record qualification](record-qualification.debugging.plan.md)
- Canonical inputs: [Extraction pipeline](../../design/entity_extraction_pipeline.md), saved native reports, and unchanged Vineyard sources and reference.
- Expected outputs: traceable coverage analysis, independently qualified conversation facts, and direct replay evidence.

## Objective

Close the gap between literal, identifiable statements and the graph in
ordinary conversation while preserving source and admission authority.

## Completion Contract

Verify that a direct statement supplies its semantic roles and original
source evidence independently of either producer. Demonstrate at least
one opening reference fact reaches the graph and that both existing
branches satisfy their contract. Distinguish missing extraction, missing
qualification, and scoring. Report native provider evidence separately.

## Scope

English Vineyard opening and its two branches in the direct class.
Included families are literal equipment descriptions, radio identities
stated with a badge, and explicit delivery times scoped to a booking
revision. Other conversational sources, unbound organization pronouns,
temporal revision activation, numeric rollups, beliefs, and agent runtime
integration require further coverage.

## Constraints And Invariants

Original bytes, fixture and reference stay fixed. A complete declarative
sentence and exact source identifiers are required. Scope, origin and
enrollment remain separate from independent semantic qualification.
Providers still return open candidates. No inferred claim can bypass
the reader, assessor, or replay consumer. The native run stays local.

## Sources Of Truth

[Extraction pipeline](../../design/entity_extraction_pipeline.md) and
[World eval contract](../../design/belief_extractor_world_evals.md).

## Incident Or Symptom

The old direct native runs show 0/38 opening facts. Only the service
card relationship reached the opening graph. Both existing incremental
branch expectations passed after the previous record fix.

## Reproduction Contract

Read the saved `live-luna.json` and `native-records.json` against the
reference and reproduce using only the Vineyard direct entrypoint.

## Timeline

- December 10: live and Stanza reports confirmed identical opening graphs.
- December 10: traces and scorer audited before implementing the fix.

## Hypothesis Ledger

| ID | Hypothesis | Supporting evidence | Contradicting evidence | Experiment | Result | Status |
| -- | ---------- | ------------------- | ---------------------- | ---------- | ------ | ------ |
| H1 | Providers omitted opening facts | Luna emitted no count values or release denials | Some booking facts have strongly aligned source and candidates | Align exact bound proposal quotes to reference sources | 18 of 38 without overlap, 17 with unverified overlap, three service citation only | supported |
| H2 | Qualification, usable identity and authority are incomplete | All 57 ordinary opening Luna candidates were unverified and none had a scoped key | Some source evidence already binds | Inspect rule coverage and authority | Calibration rules only cover narrow lead, ISO date and action forms | confirmed root cause |
| H3 | Scorer hides reconstructed facts | It initializes matched facts empty | Native opening graph retains just the card link | Inspect stored propositions and matcher | Scorer cannot recognize new typed facts. Actual graph also lacks them | supported |

## Experiment Log

Source overlap was audited separately from semantic matches. None of
the 17 overlapping unverified sets establishes a correct fact solely
from citation overlap. A scorer-only change would leave the old graph empty.

## Root-Cause Statement

The open proposal contract and the calibration-bound qualification profile
cover different sets of statements. Scope identity and authority never
activate for unsupported forms. Non-ISO model literals are additionally
unavailable in this graph proposal route. The scorer historically could
recognize keyed nodes and the card edge only.

## Fix Strategy

Add opt-in scoped declaration forms with independent literal roles and
complete sentence proof. Reuse the narrow authority and identity checks
from the record path. Add scored equivalences for independently recovered
facts with their original citations. Other forms stay unresolved.

## Current State

Implementation is paused at the user's request. Local exploratory source,
scorer and test changes remain in the worktree. The last reported test
pass preceded later experimental edits. The [conversation qualification
design](conversation-qualification.design.plan.md) now owns the design
decision before any implementation resumes.

## Decision Log

Use the existing source reader and consumer. Do not add a provider request
to qualify a provider's own output or guess organization identity.

## Evidence Log

- Baseline live report: 46 unsupported source forms and 11 unsupported
  action forms across opening, with 25 separately rejected binding members.
- Current command environment has no OpenAI credential.

## Review Log

- Two independent preflight reviews confirmed the causal boundaries and
  scoring gap. The exact citation, authority, and clause checks are in scope.

## Blockers And Limits

Live provider enablement depends on the owner's authenticated shell. Local
native Stanza and controlled Luna-transport evidence are still actionable.

## Next Action

Resume verification only after conversation qualification design review
and an implementation request.
