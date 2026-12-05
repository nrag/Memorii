# Stanza replay for saved target citations

- Work ID: stanza-target-citation-replay
- Work type: implementation
- Delivery fidelity: Level 1, direct replay experiment
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Direct relationship evidence sentence](luna-target-evidence.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Keep the frozen span prompt and reuse its saved validation proposals. Add an
opt-in Stanza pass that can shorten already bound target evidence while
preserving the full event and target spans, semantics and source scope, other
bindings, and candidate rejections. Existing replay flags and exact scoring
remain unchanged. Do not rerun Luna, run the test split, or run Hermes.

Only the training split informed the rule. The fourteen adjacent targets use
the event mention as evidence. In both shared-target cases the first event
quote reaches through the intervening coordination to the target. The optional
pass is derived from source spans and dependencies without expected labels.

## Acceptance

- Verify source-bound trims, skip ambiguous facts, and reject any amendment
  that changes another binding or the typed graph.
- Replay the existing span outputs before and after the pass using the same
  local Stanza packages and unchanged exact scorer. Measure exact target
  citations and complete graphs by language and show actual repairs.
- Provide audit evidence for retained event, edge, and completion bindings.

## Evidence and review

- The installed-source suite passed 65 tests with warnings as errors in
  network-disabled Docker. A focused review found that arbitrary object
  descendants could be mistaken for the target identifier. The rule now
  follows only identifying dependents, with a negative regression. Ruff,
  shell syntax, and diff checks passed.
- Actual cached Stanza and the unchanged scorer verified all 48 saved span
  candidates across three validation draws. Each candidate matched its
  pre-trim graph, non-assertion bindings, and rejection records. Two saved
  versions of the same Spanish shared-target note gained an exact target
  citation. Spanish exact target citations were 3/7 to 4/7, 5/7 to 6/7, and
  unchanged at 4/7 across the three draws. English exact target citations and
  all complete graph counts stayed fixed. Audit artifact:
  `/private/tmp/memorii-stanza-target-audit-final.aZr9W5/target-citation-audit.json`.
- The optional shell route wrote a separate report. No provider calls, test
  split, or Hermes invocation occurred.

## Next action

Use the audited offline results to decide whether to include this opt-in pass
in subsequent validation comparisons.
