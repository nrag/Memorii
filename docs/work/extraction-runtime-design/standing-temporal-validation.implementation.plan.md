# Validate the standing temporal Stanza baseline

- Work ID: standing-temporal-validation
- Work type: implementation
- Delivery fidelity: Level 1, direct bilingual validation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Past occurrence replay](past-occurrence-replay.implementation.plan.md)
- Related WorkPlans: [Standing Stanza validation](standing-stanza-validation.implementation.plan.md)
- Canonical inputs: frozen standing Luna prompt, strict scorer, verified Stanza repair variants
- Expected outputs: one command for fresh EN/ES validation with the repaired Stanza baseline

## Scope and completion

Promote the standalone schedule date, event article, and past-occurrence
repairs to the standing validation profile alongside existing repairs. Bind
the new profile to independently authored validation notes, preserve the
earlier comparison profile for reproducibility, and keep the standing prompt
and strict scorer fixed. Verify the command at the installed direct class
and actual offline replay before handing off live validation. The sealed
test set, production integration, and Hermes are outside the run.

## Implementation

`--standing-stanza-validation` now selects the new pinned cohort, the
frozen `standing-one-call` prompt, and the `standing-temporal-v2` replay
profile. The profile turns on standalone date and event-article rebinding
and the completed-event date and citation repair. The older cohort still
selects `standing-combined-v1` for reproducibility.

The independent validation corpus has eight pairs. Each language has five
performer links, four exact past occurrence links, and three schedule links.
It includes completed and planned events, a deadline without an exact
occurrence, and an uncertain schedule. Its source text is disjoint from the
other unsealed corpora. Corpus SHA-256
`e903c1a236328e792a129eb81c7102c01afb331fc25ce57a896170e8440c1720`.

## Verification

115 installed checks passed. The controlled direct class dispatched one
request per note under the frozen standing prompt. The actual Stanza shell
replay loaded and processed all 16 proposals offline, wrote the new profile
identity, and reported both schedule and occurrence repair records. Old
profile tests and a scoped review passed. The launcher forwards credentials
only during live evaluation. Artifacts are in
`/private/tmp/memorii-standing-temporal-validation-controlled.tVWphq`.
The source report SHA-256 is `fc905f1dc403291a9151366418ce44f2dd1f1b7cde1cff2aadd3ff683d1d08e1`
and the replay SHA-256 is `2785ff4baf58e1c73a8bce86fbf776b59ece4db721e98de504d67903e687c1f1`.

## Fresh validation results

The operator's complete run used the pinned v2 corpus, frozen standing
prompt, 16 Luna calls, and `standing-temporal-v2`. The offline audit replayed
both profiles on those same responses, using the same Stanza assets, and
reproduced the saved v2 case scores and edit records exactly. No additional
provider calls were made.

| Metric | English raw / v1 / v2 | Spanish raw / v1 / v2 |
| --- | --- | --- |
| Exact occurred_at citations /4 | 1 / 1 / 4 | 0 / 0 / 1 |
| Exact scheduled_for citations /3 | 0 / 3 / 3 | 0 / 2 / 3 |
| Directed relationships /12 | 12 / 12 / 12 | 9 / 9 / 11 |
| Exact relationship citations /12 | 5 / 8 / 11 | 5 / 7 / 9 |
| Complete graphs /8 | 0 / 2 / 5 | 0 / 2 / 3 |

V2 recovered three more English graphs and one more Spanish graph than v1.
The additional English gains came from past occurrence citations. Spanish
gained one exact occurrence and one exact schedule, with the latter fixing
the callback's event span and planned state without closing the entire
callback graph. No previously complete graph regressed. A hypothetical
schedule in the English negative control remained an extra edge. Neither
profile manufactured an asserted `occurred_at` from the deadline controls.

Live report `/private/tmp/memorii-standing-stanza-validation.cblnhnm1/direct-standing-stanza-baseline.json`
has SHA-256 `a8a5d7a08de38bef17be9d458db14679a49d29f665c2b25a4c469d874be49dbf`.
The audit `/private/tmp/memorii-standing-temporal-audit.DToiLD/standing-temporal-profile-audit.json`
has SHA-256 `5914a9fe82761124ad7dc71ae42ebeb42fb7f06f70d695c9ba0c093cd1fb3fbb`.
The sealed test set and Hermes remained untouched.
