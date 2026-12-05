# Direct Luna relationship evidence sentence

- Work ID: luna-target-evidence
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Target citations on the span baseline](luna-target-citations.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with pre-existing extraction work

## Objective and boundaries

Use the exact `event-span-refinement` live request as the control. Add one
sentence to the relationship evidence paragraph. Use only the training split
for prompt drafting. In that split, seven of eight citations per language match
the event quote and the exception needs intervening source words to reach a shared
target. Preserve the earlier comparisons, all other prompt rules and examples,
source binder, Stanza passes, and scorer. Do not run the test split or Hermes.

## Acceptance

- Demonstrate the exact span baseline and a one-sentence difference in the
  relationship evidence paragraph. Preserve earlier prompt fingerprints.
- Verify one request per note and arm on controlled EN/ES validation. Reuse
  the existing offline launcher and Stanza settings without provider calls.
- Supply the live and offline commands. Record that live quality is unmeasured.

## Evidence and review

- Training SHA-256 is
  `32bae7f157db115bc748e91099664507ec636ae59161636d441c7c936e40c06e`.
  Controlled requests reproduced the prior span system and example
  fingerprints and the earlier target-citations treatment fingerprint. Removing
  the one new sentence from the relationship evidence paragraph yields the
  exact control prompt. Independent review confirmed the insertion and shared
  replay and scoring, with no actionable finding.
- The installed-source suite passed 54 tests with warnings as errors. The
  network-disabled replay launcher processed all 16 controlled validation
  notes per arm with zero provider calls. Artifacts are under
  `/private/tmp/memorii-target-evidence-controlled.dFSY3N`. Ruff, shell syntax,
  and diff checks passed. No live, test-split, or Hermes run took place.

## Next action

Run the recorded live validation comparison and replay both saved arms with
the existing Stanza settings.
