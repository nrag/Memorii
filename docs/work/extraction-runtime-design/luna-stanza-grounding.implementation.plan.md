# Luna and Stanza source grounding prototype

- Work ID: luna-stanza-grounding
- Work type: implementation
- Delivery fidelity: Level 1, direct class evaluation
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent WorkPlan: [Direct Luna comparison](luna-workflow-comparison.implementation.plan.md)
- Related WorkPlans: [Isolated Luna stages](luna-stage-isolation.implementation.plan.md)
- Canonical inputs: existing direct runner, production typed proposal and source binder, frozen bilingual labels, local Stanza models
- Expected outputs: three-arm direct comparison, replay of saved one-call proposals, focused verification

## Objective and completion contract

Compare the existing one-call Luna and two-call Luna controls with a third arm
that reuses the exact one-call Luna proposal and applies local Stanza grounding.
The third arm must add zero provider dispatches. A standalone replay must use the
same exact scorer, validate the selected report and corpus, and report changes
per note and aggregate by language. Verify through controlled calls and one
offline replay against the installed Stanza language packs.

## Scope and boundaries

The eval runner owns the experiment. The existing Luna transport owns provider
output. The existing candidate binder and graph scorer remain authoritative.
The post-processor may repair a structurally supported citation that joins
two source fragments around coordination. Direction, predicate, polarity,
state, and graph membership belong to the Luna proposal and source validator.
Uncertain repairs preserve the base decision. Temporal-span trimming is
deferred because a dependency label alone cannot distinguish an at-time
expression from a bound such as `after noon`.
Frozen prompts, datasets, existing workflows, production entrypoints, and
write policy are outside this slice. Hermes and release qualification are
deferred. This prototype makes no production-readiness claim.

## Baseline and ownership

Use `codex/bilingual-source-extraction` at `592a0c26` with the existing local
extraction work. The baseline is dirty, including prior untracked direct-runner
files. Preserve work outside this slice. One implementation delegate owns eval
code and tests. The coordinator owns this record, usage documentation, and the
installed offline verification. A targeted review covers the comparison and
replay entrypoints. Production entrypoint binding and migration are inapplicable
because the prototype never enters production composition or persistent memory.

## Verification

Run focused controls for legacy runner behavior, one-call proposal reuse, actual
dispatch accounting, ambiguity, and repaired source evidence. Run the three-arm
entrypoint with controlled provider responses. Replay an existing live report
with locally installed Stanza models in network-disabled Docker. Retain exact
artifact paths and per-language scores. Controlled responses establish
mechanics. A saved live replay measures only the post-processing effect on
those responses and data.

## Review and remediation

- The independent reviewer identified two P2 findings. Expanding a partial
  verbatim quote could incorporate modality or negation into a definite claim.
  The live comparison could also charge for both Luna arms before discovering
  a malformed local Stanza pack. Both findings require correction and focused
  regression proof.
- Narrow the repair to coordinated text between two original fragments that
  already contain the predicate anchor and all participants. Preflight the
  selected packs before provider dispatch. Preserve the original thin runner
  and the unit boundary.
- The targeted delta review closed both issues. Regression tests use realistic
  dependency shapes for modality and negation and assert zero provider
  dispatches on a failing analyzer preflight. `remaining_validated_p1_p2: []`,
  `remaining_blocks_approval: []`, `remaining_changes_required: []`.

## Results

- `compare-hybrid` runs the same one-call and two-call controls, passes the
  original typed one-call proposal into Stanza grounding, and reports zero
  additional provider attempts. `replay-hybrid` verifies the saved report's
  corpus and source bindings and requires no credentials. These CLI identities
  describe evaluation behavior. There are no new production identities or
  persisted memory schemas. The repository identity gate passed.
- The focused Python 3.12 suite passed 48 tests with warnings as errors. The
  controlled bilingual two-note comparison made six provider calls across both
  Luna controls and none for the hybrid. Ruff, shell syntax, and diff checks
  passed.
- The network-disabled Docker replay installed and verified the current Memorii
  package. With Stanza 1.14.0 and the existing English and Spanish packs it
  scored 7/16, up from 6/16 on the same proposals. English improved from 3/8 to
  4/8. Spanish scored 3/8 in both arms. The contemporaneous two-call control
  scored 2/16. Only the English Bracken Ferry reviewer citation changed. The
  direct replay made zero new provider attempts.
- Replay artifact `/private/tmp/memorii-luna-stanza-grounding.Ev4AX8/reviewed-replay/direct-luna-stanza.json`,
  SHA-256 `fd6b4e1ee6c7e400a6c68dc194015fc7f04799a519756e58247150c95e30bde2`.
  Implementation fingerprints are `066d850c…` for the hybrid module,
  `2b0baebf…` for the direct runner, and `e8adb561…` for the shell wrapper.
  The frozen labels retain `b7924c18…`.

## Next action

The prototype is ready for a fresh paid direct comparison when requested.
Release and agent qualification remain deferred outside this WorkPlan.
