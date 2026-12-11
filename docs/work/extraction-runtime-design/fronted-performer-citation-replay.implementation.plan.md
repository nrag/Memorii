# Compare performer citation trimming with a fronted date

- Work ID: fronted-performer-citation-replay
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standing temporal validation](standing-temporal-validation.implementation.plan.md)
- Related WorkPlans: [Calendar article replay](occurrence-calendar-article-replay.implementation.plan.md)
- Canonical inputs: committed `5397b2f4`, frozen standing prompt and scorer, synthetic training examples
- Expected outputs: saved-output A/B with a separately evaluated calendar article arm

## Scope and completion

Shorten a performer citation that repeats a sentence-leading date only if
the independently bound occurrence already proves that date against the
same completed event. Preserve the performer and date relationships,
predicate anchors, spans, states, and rejection records. Verify on training
examples before replaying saved English and Spanish responses. Keep the
committed Stanza baseline as the control. No sealed test or Hermes.

## Verification and results

85 installed checks passed. Real Stanza verified training positives and
deadline negatives in both languages. Scoped review passed. The control
and calendar-only arms reproduced the saved per-case evidence. On the 16
saved standing v2 notes, the four completed comparisons retained the same
prompt and exact scorer. All 64 graph evaluations agreed with the shadow
diagnostics on strict counts and verdicts.

| Metric | Committed v2 EN / ES | Performer only EN / ES | Calendar and performer EN / ES |
| --- | --- | --- | --- |
| Exact entities | 22 / 21 | 22 / 21 | 22 / 22 |
| Directed relationships | 12 / 11 | 12 / 11 | 12 / 12 |
| Exact citations | 11 / 9 | 12 / 9 | 12 / 12 |
| Exact `performed_by` | 4 / 5 | 5 / 5 | 5 / 5 |
| Exact event states | 8 / 8 | 8 / 8 | 8 / 8 |
| Complete graphs | 5 / 3 | 6 / 3 | 6 / 6 |

Performer-only trimming shortened the English resignation citation. Its
calendar-article companion was also evaluated as a separate treatment and
kept the three previously measured Spanish gains. Every previously exact
graph and every recorded binding rejection was preserved. No provider
calls, sealed test, or Hermes were used in this replay.

Reports are in `/private/tmp/memorii-fronted-performer-ab.DlVS9e`. The
replay SHA-256 is `60e7acaf32991348c5485783d484030a9a2edbf01c38b860cfcd53aa21de9a80`
and the scorer SHA-256 is `c97cdb0d542c6f034e542bc790bbe0774aaaa979e11145f886e7fab7d63c58f8`.
