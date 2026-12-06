# Compare past occurrence citation and date repair

- Work ID: past-occurrence-replay
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standalone event article repair](standalone-event-article.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: committed standing prompt and combined replay, strict scorer, newly authored training controls
- Expected outputs: a paired saved-output comparison isolating the past occurrence repair

## Scope and acceptance

Shorten an already-bound `occurred_at` citation only when a completed event,
the linked calendar date, and an independently bound performer are proven
in one unambiguous clause. Only rebind a uniquely grounded date mention,
preserving the event, completion, unrelated evidence, and rejections. Test
on training examples before replaying saved EN/ES validation outputs. Keep
the strict scorer and standing prompt fixed. The sealed test set and Hermes
are outside scope.

## Implementation and review

The repair requires an already-bound asserted occurrence at a calendar
point, a matching completed action, and a separate asserted performer
whose proper-name span is the clause's past-tense subject. The citation
retains both event and date. The small EN/ES point-marker inventory is
training data: a direct English `on` attachment or a Spanish calendar
phrase without a boundary preposition. It keeps deadline and ambiguous
clauses unchanged. Reused date IDs or identical source spans protect the
date endpoint independently of citation shortening.

The `--past-occurrence` comparison adds one arm to the saved-standing
replay after the standalone event repair. The existing three arms and
strict scorer provide controls. No production behavior or benchmark
threshold changes with this experiment.

## Verification and results

All 114 installed tests passed. Installed Stanza verified English and Spanish
training positives and hedged or deadline negatives before the saved-output
replay. Scoped review closed both findings on point-date ambiguity and
coextensive date aliases. All three previous arms reproduced per case, and
all 64 graph evaluations agreed with shadow diagnostics on strict counts
and verdicts.

| Metric | Combined baseline EN / ES | Standalone event EN / ES | Plus past occurrence EN / ES |
| --- | --- | --- | --- |
| Exact entities | 16 / 14 | 17 / 16 | 17 / 17 |
| Directed relationship matches | 6 / 8 | 7 / 9 | 7 / 10 |
| Exact relationship citations | 4 / 5 | 5 / 6 | 6 / 7 |
| Exact occurred_at citations | 0 / 0 | 0 / 0 | 1 / 1 |
| Exact scheduled_for citations | 3 / 4 | 4 / 5 | 4 / 5 |
| Exact event-state matches | 4 / 6 | 5 / 7 | 5 / 7 |
| Complete graphs | 2 / 2 | 2 / 2 | 3 / 3 |

The English and Spanish smoke-drill cases became complete by retaining the
performer relation and shortening occurrence evidence to the event and date.
Spanish also recovered the date span without an article. No complete graph
or source-binding rejection regressed. The two gains are translations of
the same scenario. The repair stays opt-in. Replay made zero provider calls
and used neither the sealed test set nor Hermes.

Reports are in `/private/tmp/memorii-past-occurrence-ab.wN9sI6`. Replay
SHA-256 is `43345eefe71355885328a75c8baf25476c55067a144962e70be6f34e540967d7`
and scorer SHA-256 is `2a514fadda1b8818d127669c41e4627e7f5b88c568696c7361ecd26b468246e8`.
