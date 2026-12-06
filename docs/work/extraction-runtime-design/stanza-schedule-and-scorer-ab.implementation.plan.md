# Compare Stanza schedule repairs and scoring diagnostics

- Work ID: stanza-schedule-and-scorer-ab
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [English assignment edits](luna-english-assignment-edits.implementation.plan.md)
- Related WorkPlans: [Target citation replay](stanza-target-citation-replay.implementation.plan.md)
- Canonical inputs: frozen standing prompt, existing exact graph scorer, training demonstrations, saved EN/ES validation draws
- Expected outputs: isolated article and schedule comparisons and a same-graph shadow scoring report

## Scope and completion

Use only training notes and synthetic training controls to design and verify
the transformations before measuring the saved validation draws. Preserve
the existing replay as the control. Each supported transformation must rebind
to the same source, preserve existing rejections and unrelated bindings, and
leave event states and relationship semantics intact. Hold the existing
scorer fixed for all Stanza arms. Then apply the shadow scorer to the same
immutable graph inputs and verify strict metrics and verdicts agree.

## Implementation and review

The article guard preserves the determiner of a clause subject in assignment
evidence. The schedule repair requires an already-bound asserted schedule,
the same bound planned event and assignment, unambiguous dependency
connections, and a source-exact result. It preserves rejected facts, and it
can narrow only a date endpoint that no other graph member references.
Standing assets, the default Stanza behavior, and the exact scoring code
are unchanged. The new runner verifies both saved comparison manifests and
reproduces the per-case scores and edits of the current Stanza control.

Review used newly authored positive training notes and identified scope
loss on explicitly hedged or modal training negatives. The narrowed guard
preserves the full evidence on these patterns, including a Spanish modal
control. Review also led to rejecting duplicate manifest identities and
comparing strict verdicts computed from the legacy and shadow counters.
The shadow scorer documents exact and covering-only evidence, missing links,
commitment and attribution mismatches, mention spans and types, and states.

## Verification and results

87 installed tests passed with warnings as errors. Installed English and
Spanish Stanza packs also passed the newly authored training positives and
the modal or hedged negatives before loading the comparison reports. The
two saved draws each reuse the same 16 validation notes across four Luna
prompt arms, so each aggregate describes 64 evaluated outputs per language
from eight distinct notes. The current control reproduced the
original saved replay per case. No additional provider attempts were made.

| Metric | Current | Article guard | Schedule repair |
| --- | --- | --- | --- |
| English complete graphs /64 | 23 | 23 | 27 |
| Spanish complete graphs /64 | 25 | 25 | 31 |
| English exact schedule citations /24 | 6 | 6 | 14 |
| Spanish exact schedule citations /24 | 8 | 8 | 14 |
| English exact citations, all relationships /96 | 48 | 50 | 56 |
| Spanish exact citations, all relationships /96 | 53 | 55 | 59 |

With the standing prompt alone, complete graphs increased from 3/16 to 4/16
in English and from 1/16 to 3/16 in Spanish with schedule repair. The article
guard recovered four exact assignment citations across all arms without
changing complete graphs. Schedule repair gained ten complete graphs and
lost none. It kept all event states and source-binding rejection records.
The two Spanish endpoint improvements came from rebinding a date while
retaining the article in its evidence. Neither operation admitted a rejected
reported fact or changed a planned state. That run evaluated the two repairs
independently.

Shadow scoring checked 384 graph pairs with zero differences in shared
counts and strict graph verdicts. It distinguished 17 English and 13 Spanish
covering-only citations remaining after schedule repair from 18 English and
20 Spanish expected edges without a directed match. The existing strict
score remains the decision metric.

Reports are in `/private/tmp/memorii-stanza-schedule-ab.zeTdFp`. The replay
SHA-256 is `f1e36a20a2a6a4b58d3cb78f0042c291788847f47288c86f7eea412b2b46a917`
and the scorer SHA-256 is `62570af6e3e5840f00ef0ea9596f701ef762e6128eac667672146c6d3e361a8d`.
The sealed test set and Hermes remained outside the experiment. No production
promotion is implied by the saved validation evidence.

## Combined follow-up

Replayed the current pass and the combined repairs on the same two saved
EN/ES draws. Each per-case control result matched the earlier independent
comparison. All 46 focused installed tests passed. The runner used the
same standing prompt, saved proposals, Stanza packs, and strict scorer.

| Metric | Current pass | Combined repairs |
| --- | --- | --- |
| Standing prompt English complete graphs /16 | 3 | 4 |
| Standing prompt Spanish complete graphs /16 | 1 | 3 |
| All prompt arms English complete graphs /64 | 23 | 27 |
| All prompt arms Spanish complete graphs /64 | 25 | 31 |
| English exact schedule citations /24 | 6 | 14 |
| Spanish exact schedule citations /24 | 8 | 14 |
| English exact citations across predicates /96 | 48 | 58 |
| Spanish exact citations across predicates /96 | 53 | 61 |

The pair gained ten complete graphs and eighteen exact citations with zero
losses. Citation gains passed the additivity check on every saved output.
The combined run retained every graph recovered by either repair alone, and
every per-case source-binding rejection and matched event-state count held.
256 graph pairs had identical strict scores and verdicts in the shadow
comparison. The sealed test set, Hermes, and live providers were outside
the run. Production controls remain unchanged.

Reports are in `/private/tmp/memorii-stanza-combined-ab.hlQg2a`. The replay
SHA-256 is `e7c4ed6436c4eba47fde4de061921a5fd4708c6947d9fc2e0acb48bb6edfbf1f`
and the scorer SHA-256 is `48744c20e214b3da8048f67c59082ab772a62fe10d496b7c59474bff5e4db8b0`.
