# Validate the combined Stanza baseline on fresh notes

- Work ID: standing-stanza-validation
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction validation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Combined Stanza replay](stanza-schedule-and-scorer-ab.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: frozen standing Luna prompt, combined Stanza replay, strict exact graph scorer
- Expected outputs: one command for fresh EN/ES validation and a versioned standing Stanza report

## Scope and completion

The new standing validation workflow uses the article guard and schedule
evidence repair together. Freeze the standing Luna prompt and strict scorer.
Keep older experiment profiles reproducible and confine the new launcher to
an independently authored validation-only corpus with eight notes per
language. Verify the installed direct production class and actual offline
Stanza playback with controlled responses, then supply one live command.
The sealed test set, production integration, and Hermes are outside scope.

## Implementation

`--standing-stanza-validation` selects the full pinned corpus, the frozen
`standing-one-call` workflow, and the `standing-combined-v1` replay profile.
The profile uses the previous scope and punctuation handling with the
assignment article guard and schedule evidence repair. It reports the usual
strict scores and the profile identity. The historical workflow retains its
original replay and output name. The operator's credential goes only to
the provider step.

The independently authored validation corpus contains eight rows per language
with schedule evidence, approved assignments, mixed temporal bindings, and
negative controls. The exact source texts are disjoint from the other
unsealed corpora. Corpus SHA-256
`e080374ee54619391f11d91e71dfb2913d8a5fbda1504d7c04246565578e7466`.

## Verification

All 88 installed checks passed with warnings treated as errors. A controlled
direct run captured one request per note and verified the standing prompt
assets. Actual Stanza replay processed all 16 controlled proposals offline
and recorded the combined profile. The saved reports are in
`/private/tmp/memorii-standing-stanza-validation-controlled.7Axs3K` with
source report SHA-256 `096bc3aa478171a2236c76dc4884eff40a1d3f195973419ac6557ccfab4d3ae1`
and replay SHA-256 `eaa287ea3f5c5e588b9c2c2a728957941a008e626b9d570fd766e2e3ccaf46b5`.
The launcher and shell guards verified validation-only routing and the
credential boundary. The scoped review found no actionable issues.

## Fresh validation result

The complete operator run used the frozen standing prompt, 16 Luna calls,
and the `standing-combined-v1` replay. With the strict scorer, exact
`scheduled_for` citations went from 0/6 to 3/6 in English and 1/6 to 4/6
in Spanish. Complete graphs went from 0/8 to 2/8 in each language. The
four gains were the bilingual bell rehearsal and paired sampling examples.

The six improved schedule citations were all from the pre-existing
leading-article cleanup. The new schedule repair made zero changes. Of
the twelve bound schedule links, eleven lacked the bound asserted
assignment required by the new repair. A replay using the previous Stanza
settings on the identical responses reproduced all sixteen case scores
and edits. The complete-graph and citation improvements are therefore
from Stanza generally, with no incremental gain for the combined repairs
on this validation draw. Neither replay called Luna.

The combined report is in `/private/tmp/memorii-standing-stanza-validation.rfrdqh3l`
with SHA-256 `046918442e4b162b087e4c3b2500d54a90fe64ea7a7956c2be32f5ef1d0dfe2f`.
The previous-pass replay is in `/private/tmp/memorii-standing-stanza-validation-audit.oeGipa`
with SHA-256 `2727d12660ef1d7ea78062387a8408509b46b0f693eeca93396461005681740c`.
The sealed test set and Hermes were outside this comparison.
