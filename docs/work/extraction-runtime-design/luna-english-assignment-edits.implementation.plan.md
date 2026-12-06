# Compare two English assignment example edits

- Work ID: luna-english-assignment-edits
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Planned assignment confirmation](luna-planned-assignment-confirmation.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: frozen standing prompt at `1a32be27`, frozen planned-assignment demonstrations, English training edits
- Expected outputs: two separate comparisons on one fresh, bilingual validation corpus

## Objective and completion contract

Isolate one shorter English `scheduled_for` citation and one English contrast
between an open offer and accepted responsibility. Share the two unmodified
comparison arms across the run. Verify the direct installed class receives
the expected assets, the runner processes the complete fresh EN/ES corpus,
and the saved proposals replay through the unchanged Stanza pass and scorer.

## Scope and decisions

- The standing and unedited planned-assignment arms are both retained.
- Both candidates use the same prompt, response schema, and Spanish examples.
- Only training material changes the English examples. Fresh validation
  notes are authored independently and are reserved for measurement.
- The sealed test set and Hermes are outside scope.
- Prompt binding follows [Prompt Contracts](../../design/prompt_contracts.md).
  The frozen control assets come from `1a32be27` and the exact unedited planned
  messages recorded in the parent WorkPlan. This changes only eval assets,
  dispatch selection, and reporting. Storage and production integration have
  no migration, rollout, or compatibility work for this experiment.

## Requirement coverage

| Requirement | Verification |
| --- | --- |
| Standing and planned controls are frozen | The installed runner enforces both fingerprints and the captured provider inputs match them |
| Two isolated comparisons | Each edit changes one English demonstration only, uses the planned arm as its control, and keeps the response schema and all Spanish demonstrations identical |
| Validation is fresh and bilingual | Independently authored corpus `3de314032beae3ae4640ba3bc4ff7192a6ef6f96ffc02d19b78c0d02a41776ab` has eight rows per language, six planned assignments, three schedule links, and two negative controls per language |
| One command uses direct production classes and offline Stanza | The controlled Python launcher check selects only this split. The installed class processes all four arms and the shell replay runs with networking disabled |

## Verification

80 installed tests passed with warnings as errors. The controlled comparison
sent 16 simulated requests per arm. The actual installed Stanza replay used
identical analyzer assets on 16 nonempty proposals for each arm and made zero
provider calls. Reports are in `/private/tmp/memorii-english-assignment-edits-controlled.QbQ5V9`.
The manifest SHA-256 is `6ef4056e235a632ef59a1da479f075c15f935a10a7b85acb4aeb37ec26f95651`.
The replay SHA-256 is `ce3a337a018b5c66c5cb8d08dd76ea8a6f1f727c264dafe3a221ad598e7e6a34`.
The local experiment makes no production behavior, migration, rollout, or
release qualification claim. Live quality is measured in the operator run.

The independent scoped reviewer verified English-only changes, both control
fingerprints, source binding, separation from prior unsealed corpora, and
the validation-only selection. No actionable finding remained.
`remaining_validated_p1_p2: []`

```sh
python3 evals/source_extraction/run_relationship_validation.py --english-assignment-edits
```

## Live validation

Two completed live runs used the same validation corpus, prompt fingerprints,
model, and Stanza settings. Each run used 64 provider attempts. The latest
replay is in `/private/tmp/memorii-english-assignment-edits.9ajigi80` with
SHA-256 `ffe534fb6aa4192aba7b6720c10b3c4d321d3cabde0e33a0ea00014b6ef85cf8`.

| Arm | EN exact cites /12 | EN exact schedule cites /3 | EN accepted assignments /3 | EN complete graphs /8 | ES planned assignments /6 | ES complete graphs /8 |
| --- | --- | --- | --- | --- | --- | --- |
| Standing | 4 | 0 | 0 | 1 | 2 | 0 |
| Unedited planned | 5 | 1 | 1 | 3 | 4 | 3 |
| Short schedule citation | 7 | 1 | 1 | 2 | 4 | 4 |
| Accepted responsibility | 8 | 1 | 3 | 6 | 5 | 5 |

Full assignments require the typed event and assignee, the bound `planned`
state, and the correct asserted `assigned_to` link. The short-citation arm
fixed the English scoreboard schedule quote and lost the digitizing quote.
It also lost a planned state on the tide-recordings case. The responsibility
arm recovered the two missed English accepted assignments and a clean
negative control. It lost two Spanish schedule links relative to the planned
arm in the latest draw. No arm added a planned state or `assigned_to` link
on the negative controls.

The earlier replay in `/private/tmp/memorii-english-assignment-edits.qx2n6yst`
had English complete graphs of 2/8 standing, 4/8 planned, 2/8 short-citation,
and 3/8 accepted-responsibility. Spanish scores were 1/8, 2/8, 5/8, and 5/8.
Accepted responsibility improved the accepted subset in both languages across
both draws. English complete-graph preservation varied, and the short-citation
arm improved English schedule evidence in neither draw. The standing baseline
remains the reference. The sealed test and Hermes were outside these runs.

## Cause of the lost graphs and schedule links

In the earlier draw, accepted responsibility gained the listening-booth and
tide-recordings graphs and lost the trail map, digitizing, and conditional
radio graphs versus the planned arm. The trail map had a correct event and
planned state, but Luna marked the assignment `reported` and attributed it
to the assignee. The digitizing schedule cited the whole booking sentence
instead of the action and date. The conditional note introduced two extra
mentions, without adding a planned state or a relationship. No binder
rejection or Stanza repair accounted for these three losses.

In the latest draw, the Spanish digitizing schedule bound to the span
including `el` and cited the whole plan clause. The shorter calendar-date
span is the expected endpoint. On the scoreboard, all three rejected facts
had their subject, object, and predicate anchor inside the evidence. Luna
added `El plan` as their attributed source but left it outside each quote.
The binder correctly rejected all three. The acceptance edit did not change
the Spanish messages and the two runs share the same prompt fingerprints.
These are observed output failures, with variation across provider draws.

A training-only follow-up could keep the accepted-responsibility demo and
isolate two bilingual additions. One would contrast a direct confirmation
and an adopted schedule with a genuinely relayed claim whose source is in
the quote. The other would demonstrate an explicit calendar date as the
entity and an action-plus-time phrase as the schedule evidence. Separate
validation comparisons would distinguish commitment from citation changes.
Use newly authored training notes and fresh EN/ES validation, holding the
standing prompt, Stanza, and scorer fixed.
