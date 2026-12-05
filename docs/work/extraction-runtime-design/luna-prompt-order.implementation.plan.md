# Luna prompt ordering comparison

- Work ID: luna-prompt-order
- Work type: implementation
- Delivery fidelity: Level 1, direct class experiment
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent WorkPlan: [Direct Luna comparison](luna-workflow-comparison.implementation.plan.md)
- Related WorkPlans: [Luna and Stanza prototype](luna-stanza-grounding.implementation.plan.md)
- Canonical inputs: existing persona and current one-call prompt assets, frozen direct corpora, existing production binder and exact scorer
- Expected outputs: order-only direct comparison, paired scores, prompt fingerprints, and controlled verification

## Objective and completion contract

Allow a paired direct comparison of the selected one-call baseline against a
permutation of the same system prompt. The variant moves grounding, scope,
and event-state instructions immediately after the goal and puts the existing
formatting instruction last. Verify over the request actually passed to the
provider seam that the change is confined to the system text's ordering. The
construction must retain every original instruction and example.

The comparison must report exact graph scores, paired passes and failures,
and provider attempts for English and Spanish. Use controlled responses to
establish the wire difference and runner behavior. Model accuracy is a
separate live measurement for the operator's private credential.

## Scope and ownership

The eval-only runner owns the experiment and reuses the same production Luna
transport, structured response schema, candidate binder, and graph scorer.
Existing production and staged prompts, demonstrations, corpus labels,
standard modes, and evaluator semantics remain controls. The comparison does
not instantiate Stanza or Hermes. It introduces no production or persistent
memory entrypoint. `compare-prompt-order` names the experiment's behavior.

The base is the `codex/bilingual-source-extraction` worktree at `592a0c26`
with pre-existing extraction work. A single implementation delegate owns eval
code and tests. The coordinator owns usage and closure evidence.

## Verification and results

- The 52 focused tests passed with warnings treated as errors. Ruff, shell
  syntax, identity hygiene, and the diff check passed. Source content,
  demonstrations, model settings, schema including key order, and all request
  properties except system text are identical between the two arms.
- Offline Docker verified the installed package and invoked the direct
  entrypoint on all 16 notes with controlled SDK responses. Both the persona
  and current controls each had 16 paired cases and 32 controlled dispatches.
  Reports under `/private/tmp/memorii-luna-prompt-order.nEYsKx/` identify the
  original and reordered prompt fingerprints. The mock responses verify
  pairing and request composition, with no provider quality inference.
- Frozen implementation SHA-256 prefixes are `a64b00a8` (permutation),
  `4326d02f` (direct runner), and `2f634486` (shell wrapper). The frozen
  comparison corpus still hashes to `b7924c18...`.
- Independent focused review found no actionable product or evidence finding.
  `remaining_validated_p1_p2: []`. The runner completes the original arm
  before the reordered arm and records that order in the report. This is an
  exploratory comparison. Measure any apparent gain independently before
  updating the production prompt.

## Next action

Run the live paired comparison from the operator's credentialed shell. Live
quality evidence is intentionally separate from implementation completion.
