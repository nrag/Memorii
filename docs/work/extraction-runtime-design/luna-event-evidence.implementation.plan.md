# Direct Luna completion binding and target citations

- Work ID: luna-event-evidence
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Event mention boundaries](luna-event-spans.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Keep `coordinated-events-and-types` as the control and retain the exact prior
span, denial, and duplicate completion instructions in the new treatment. Add
instructions to attach a completion to the full source event occurrence and
cite the shortest sufficient verbatim span for each target relationship. Keep
comparison inputs, provider schema, source binder, Stanza and exact scorer
fixed. Do not run the held-out test split or Hermes.

Read only `event-integrity-v1/training.labels.jsonl` for prompt drafting. In
the training annotations, an adjacent target is already covered by the event
quote. For a shared target, the first target citation includes all intervening
source words. The actor is required in performer evidence. Completed states are
attached to typed event mentions. No new source examples enter either arm.

## Acceptance

- Verify the exact control and previous span request fingerprints. Verify that
  the new treatment differs only by the two evidence instructions.
- Verify the direct validation A/B with a controlled SDK and replay both
  saved arms under the original Stanza settings without a provider call.
- Record the live validation command and separate offline replay command.

## Evidence and review

- The training source SHA-256 is
  `32bae7f157db115bc748e91099664507ec636ae59161636d441c7c936e40c06e`.
  Prompt review did not inspect validation or test notes or reports.
- Controlled and independent checks reproduced the prior coordinated control
  and the prior span system fingerprint. Removing just the two new rules
  yields the exact prior span prompt, with the demonstration messages held
  fixed. Independent review found no actionable issue.
- The installed-source suite passed 52 tests in network-disabled Docker with
  warnings as errors. The operator replay route processed all 16 controlled
  proposals per arm with the existing Stanza settings and zero provider calls.
  Evidence is in `/private/tmp/memorii-event-evidence-controlled.ow0kzX`.
  Ruff, shell syntax, and diff checks passed. No live call, test split, or
  Hermes run took place.

## Next action

Run the recorded EN/ES validation A/B and replay both saved live arms with the
unchanged Stanza settings.
