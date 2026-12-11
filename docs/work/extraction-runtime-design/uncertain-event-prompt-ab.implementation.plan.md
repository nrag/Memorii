# Compare training examples for uncertain events

- Work ID: uncertain-event-prompt-ab
- Work type: implementation
- Delivery fidelity: Level 1, direct bilingual evaluation
- Status: complete, candidate retained as an experiment
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standing temporal validation](standing-temporal-validation.implementation.plan.md)
- Related WorkPlans: [Performer citation replay](fronted-performer-citation-replay.implementation.plan.md)
- Canonical inputs: committed `5397b2f4`, frozen standing prompt and strict scorer, training-only contrasts
- Expected outputs: a direct EN/ES prompt A/B with the committed Stanza profile on both arms

## Scope and completion

Compare the exact standing prompt against a training-only few-shot variant.
Teach explicit schedule confirmation and merely speculative plans while
keeping independently grounded mentions. Measure on a separate, independently
authored corpus and hold the committed Stanza profile and strict scorer fixed.
Use direct extraction classes. The sealed test set and Hermes are excluded.

The fresh corpus contains 16 validation notes, eight per language: three
confirmed pairs, three speculative pairs, and two mixed pairs. Its SHA-256
is `50d50668dd60a8ba06f7572a73a9101d86fcb96b221c65ce839b1ced05f7eaea`.

## Implementation

`--uncertain-event-validation` runs the standing prompt and a single
candidate that appends two bilingual training pairs. The standing prompt,
response schema, and original examples match their frozen fingerprints.
The candidate demonstration SHA-256 is
`93fcdc01f69e79aa57cd40e9428c58477a697d3d34d502248aaec97263fe0318`.
Both replays use the committed `standing-temporal-v2` option set without
the later calendar or performer experiments. The launcher sends credentials
only to the live phase. There is no live credential in the agent process.

## Verification

131 focused checks passed against the installed wheel with networking
disabled. Controlled transport captured 32 requests, eight per language
and arm. The shell replay processed all 16 proposals in each arm with
standing-temporal-v2 and zero additional provider requests. Its input SHA-256
matches the direct report, and each case includes the strict normalized graph
counts. The controlled reports are in
`/private/tmp/memorii-uncertain-event-validation-verified.bixLMm`.
Controlled responses verify wiring and do not measure Luna quality.

## Live result

The complete paired live run is in
`/private/tmp/memorii-uncertain-event-validation.m4pu9dy6`. The model was
`gpt-6-luna`, all 32 attempts were accepted, and both arms used
`standing-temporal-v2` with zero additional provider attempts. The replay
hash matches the raw comparison, and the arm hashes and prompt fingerprints
match their saved reports. Only the candidate demonstration fingerprint
changed. The replay SHA-256 is
`18cde31718d55cd9cacba755153ce19a6e417e5d811c758ae3d259ff39e85510`.

| Strict measure after Stanza | English standing to candidate | Spanish standing to candidate |
| --- | --- | --- |
| Complete graphs / 8 | 0 to 0 | 0 to 0 |
| Exact entities / 25 | 13 to 12 | 11 to 12 |
| Directed assignments / 5 | 3 to 4 | 3 to 3 |
| Directed schedules / 5 | 4 to 4 | 2 to 3 |
| Exact citations / 10 | 4 to 6 | 5 to 4 |
| Exact planned states / 5 | 4 to 4 | 3 to 4 |
| Speculative action mentions / 5 | 2 to 1 | 3 to 1 |

No speculative action was promoted to an asserted assignment or schedule by
either arm. Source binding rejected three graph members per arm. The
candidate recovered the English engraving assignment and the Spanish
planetarium and hydrography links. It lost the Spanish seed-bank assignment
at binding and mislabeled the Spanish engraving schedule as a deadline.
The standing Stanza pass shortened two English schedule citations that
already matched exactly, accounting for the entire post-Stanza English
citation gap. English exact citations were tied at six before replay.

The strict scorer could not award a complete graph in this run because
every note requires a `date` entity and both arms used `time_expression` for
calendar mentions, with 19 of 20 exact calendar spans in each arm before
replay. Earlier standing validation labels and the frozen demonstrations use
`time_expression`. Some other misses need individual review, including
legitimate source-grounded facts absent from the labels. The official labels,
scorer, and baseline were kept intact. The mixed validation result did not
justify promoting the prompt candidate.

## Next action

Before another live comparison on this corpus, audit the validation labels
against the standing extraction contract and replay the saved outputs.
