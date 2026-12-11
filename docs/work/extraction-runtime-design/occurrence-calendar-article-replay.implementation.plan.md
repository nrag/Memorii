# Compare occurrence repair for calendar articles

- Work ID: occurrence-calendar-article-replay
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standing temporal validation](standing-temporal-validation.implementation.plan.md)
- Related WorkPlans: [Past occurrence repair](past-occurrence-replay.implementation.plan.md)
- Canonical inputs: committed `standing-temporal-v2`, frozen strict scorer, independent training controls
- Expected outputs: causal diagnosis and saved EN/ES validation A/B

## Diagnosis and scope

Commit `5397b2f4` records the verified standing temporal v2 baseline.
The three Spanish misses all have a bound occurrence, performer, and
completed action. In two, the definite determiner attaches directly to
the root's date head but is outside the date entity span. The existing
marker check rejects that extra token and leaves the actor in the citation.
In the third, the date precedes the performer, with a comma marking the
boundary. The baseline requires a trailing date and leaves the article
inside that date span.

The experiment allows a syntactically attached article in the date gap
and a narrowly supported fronted date. The former can preserve the
article in a shortened citation, and the latter can narrow the date span
while retaining the whole occurrence citation. Independently authored
training cases establish the guard. Maintain the explicit date-head
attachment, established performer and completed state, and all unrelated
bindings and rejections. Compare with the committed profile using the
same saved EN/ES responses and strict scorer.

## Verification and results

All 122 installed checks passed. Installed Stanza verified independently
authored training positives and controls for deadlines, detached articles,
and shared dates before the replay. Scoped review found no actionable
defects. The committed control reproduced every saved v2 case and all 32
graph evaluations agreed with shadow diagnostics on strict scores.

| Metric | English v2 / candidate | Spanish v2 / candidate |
| --- | --- | --- |
| Exact entities | 22 / 22 | 21 / 22 |
| Directed relationships | 12 / 12 | 11 / 12 |
| Exact relationship citations | 11 / 11 | 9 / 12 |
| Exact `occurred_at` citations | 4 / 4 | 1 / 4 |
| Exact event states | 8 / 8 | 8 / 8 |
| Complete graphs | 5 / 5 | 3 / 6 |

The candidate repaired the graduation and audition citations, then narrowed
the resignation date while preserving the full date-first citation. All
three Spanish notes became complete. English matched the v2 control per
case. No binding rejection or matched event state changed. The opt-in
candidate remains separate from the committed baseline.

Report directory `/private/tmp/memorii-occurrence-calendar-article-ab.PIw1Ng`.
Replay SHA-256 `1d1ee74bfed564fd5d349c4cc39a5eda52a9822ad8d3e403d2d86a70142e10e7`.
Scorer SHA-256 `2741524b70113e329f6adc49305be2fafd6b2fe69c552cebde30604b3500e2df`.
The replay made zero provider calls. The sealed test set and Hermes were
outside the run.
