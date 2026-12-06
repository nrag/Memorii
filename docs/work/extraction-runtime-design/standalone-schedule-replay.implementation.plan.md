# Validate a standalone schedule date repair

- Work ID: standalone-schedule-replay
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Standing Stanza validation](standing-stanza-validation.implementation.plan.md)
- Related WorkPlans: [Combined Stanza replay](stanza-schedule-and-scorer-ab.implementation.plan.md)
- Canonical inputs: committed combined baseline, frozen standing prompt and strict scorer, new training controls
- Expected outputs: an isolated A/B on saved EN/ES validation proposals

## Scope and acceptance

Preserve the committed combined baseline. A standalone schedule can only
rebind the date of an already-bound asserted schedule with a matching
planned-state cue. Preserve the assertion itself, all other graph members
and quotes, and all rejection records. Prove the transform first on freshly
written training positives and uncertainty controls. Then compare both
profiles on the same saved standing validation proposals. Keep the sealed
test set and Hermes outside the run.

## Implementation and review

Commit `9296f408` records the combined baseline. The standalone arm only
detaches a syntactically supported article from an exact numeric calendar
span. It requires a matching planned cue within the same assertion, keeps
the entire citation, and rejects reused dates and structurally ambiguous
or hedged contexts. Review identified leading hedges outside a provider's
citation as a blind spot. The guard now checks the whole source sentence
and training controls cover the boundary in both languages.

The runner's `--standing-comparison` mode verifies the original standing
prompt assets, saved combined profile, and identical standing validation
corpus before replay. It checks the per-case control against the existing
report and computes both arms with the same strict score.

## Verification and results

All 97 installed checks passed with warnings as errors. Real Stanza parsed
the new English and Spanish training positives and preserved modal or hedged
training controls before the validation replay. Independent review confirmed
the whole-sentence safeguard and found no remaining scoped issue.

The saved A/B kept English exact schedule citations at 3/6, Spanish at
4/6, and complete graphs at 2/8 per language. The one Spanish repair narrowed
the evacuation drill date to its exact labeled span without changing the
citation. The event mention and evidence still included a leading article
absent from the gold spans, so this case did not become an exact schedule
or graph. Matched event-state counts and source-binding rejections were
identical on every note. The 32 paired graph scores agreed with shadow
diagnostics. The standalone extension stays experimental.

Reports are in `/private/tmp/memorii-standalone-schedule-ab.oyC7Qi`. Replay
SHA-256 is `50128625481bc9f57462174731048954e9ac5b0af5adfde8e02036c3b15445d8`.
Scorer report SHA-256 is `4668b064b40ce6c56f279d22b1e2c7e3df750d0ef21c112d6f2e8726e7d707e9`.
The comparison used zero provider calls and left the sealed test and Hermes
outside the run.
