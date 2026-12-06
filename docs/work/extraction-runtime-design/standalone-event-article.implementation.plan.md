# Compare standalone event article repair

- Work ID: standalone-event-article
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standalone date repair](standalone-schedule-replay.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: committed standing prompt and combined replay, strict scorer, synthetic training controls
- Expected outputs: a comparison of the combined baseline, standalone date repair, and event article repair

## Scope and completion

Recognize a definite article attached to a common-noun
event. Rebind the event mention, its linked planned action span, and the
schedule citation together. Keep the scheduled relationship, date contract,
state meaning, and all unrelated quotes and rejections. Skip named or
shared events, ambiguous boundaries, and uncertain schedules. Check the
rule on training controls before replaying saved EN/ES validation outputs.
The existing standing prompt, scorer, sealed test, and Hermes are outside
the change.

## Implementation and review

The opt-in rule rebases a schedule-bound common-noun event only when its
leading determiner is independently identified, the event is the subject
of its grounded scheduling cue, and the scope checks from standalone date
repair pass. All three edited quotes are validated together. A named span,
a proper-noun component even without a named span, another reference to
the event, or another overlapping action protects the existing boundaries.
The bilingual training examples and named, shared, and hedged controls
were authored independently of the saved validation cases.

## Verification and results

103 installed tests passed. The actual Stanza packs verified English and
Spanish training positives and modal or hedged controls before the replay.
Scoped review closed the named-event finding using a proper-noun control
without NER output. The current and date-only arms matched their previous
saved scores and edits per note. All 48 graph evaluations agreed with
shadow diagnostics on strict counts and verdicts.

| Metric | Combined baseline EN / ES | Date only EN / ES | Event and date EN / ES |
| --- | --- | --- | --- |
| Exact entities | 16 / 14 | 16 / 15 | 17 / 16 |
| Directed schedule matches | 3 / 5 | 3 / 5 | 4 / 6 |
| Exact schedule citations | 3 / 4 | 3 / 4 | 4 / 5 |
| Exact event states | 4 / 6 | 4 / 6 | 5 / 7 |
| Complete graphs | 2 / 2 | 2 / 2 | 2 / 2 |

The corrected schedules were the English and Spanish versions of the
evacuation rehearsal. Both still missed the annotation for the previous
smoke drill's citation; the Spanish note also retained the date article on
that past edge. No source-binding rejection changed. The extension stays
opt-in. It did not make provider calls or use the sealed test or Hermes.

Reports are in `/private/tmp/memorii-standalone-event-article-ab.kzATO4`.
The replay SHA-256 is `2cadf4d08659d0ca099f1edd93e954e3d43bed7e3029d1734b98dba2ce77d622`
and the scorer SHA-256 is `7cf7132814c374a2693bb0d78f7d6cdf9570b1fe757a1662675ac831d04eada6`.
