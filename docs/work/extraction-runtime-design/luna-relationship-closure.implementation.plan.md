# Direct Luna event references and relationship labels

- Work ID: luna-relationship-closure
- Work type: implementation
- Delivery fidelity: Level 1, direct prompt comparison
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Luna prompt quality and Stanza citation replay](luna-prompt-quality.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with existing uncommitted extraction work

## Objective and acceptance

Compare the frozen one-call draft against one refined relationship prompt on
eight fresh English and eight fresh Spanish notes. The refinement instructs
the model to declare source-supported event entities, close relationship
references, and choose consistent predicate roles across paraphrases. Keep
the original control request, source binder, response schema, Stanza citation
pass, and exact graph scorer. Do not change production composition or run an
agent integration. The experiment allows one provider attempt per note per arm.

Canonical sources are `docs/design/prompt_contracts.md`,
`docs/design/semantic_ingestion_architecture.md`, the prior direct comparison
in `/private/tmp/memorii-prompt-quality-live/direct-prompt-quality.json`, and
the existing runtime and scorer. The English antenna note had a relationship
whose proposed subject was absent from `entities`. Separate this diagnostic
from source rejection and exact metrics. The prior relationship variant also
showed label and direction drift for departure, distribution, and signature.

## Boundaries and verification

- The prompt adds examples of canonical direction and an in-response reference
  check while preserving the open type and predicate space. Earlier comparisons
  remain available and keep their original prompts and report names.
- `direct live compare-relationship-closure` uses the installed Luna transport,
  the source binder, and the same exact scorer. The experiment runner records
  missing graph references from typed proposals before binding.
- `direct replay replay-relationship-closure` verifies the comparison and report
  hashes and runs the existing citation trimming in a network-disabled container.
- Freeze and verify the fresh graph-first corpus, test control wire parity and
  one dispatch per note at the fake SDK seam, and verify both saved arms replay
  with zero additional dispatches. Record the two operator commands.

## Evidence and review

- The corpus writer froze 16 examples under digest
  `ff1e77bf255157aadc874f8fdbdb1ae5c5f89761ee9fbbcbb2831311338fad2f`.
  Exact-span and sentence-disjointness verification passed. Each language
  contains 29 typed mentions, 15 directed relationships, and four event states.
- Independent review verified the original prompt and one-call path, the open
  label guidance, and both Docker routes. It found a diagnostic conflation
  between undeclared IDs and emitted mentions with rejected source evidence.
  The report now recognizes rejected declarations separately, with a passing
  regression. No validated finding remains open in this slice.
- Installed-source Docker verification passed 47 tests with warnings as errors.
  The controlled SDK saw exactly 32 dispatches and the control fingerprint
  matched the historical baseline. The test also verified distinct diagnostics
  for dangling and source-rejected references, along with normal source binding
  and scoring for declared events. Ruff, shell syntax, and diff checks passed.
- The operator replay route completed all 16 controlled proposals for both
  arms using cached English and Spanish Stanza packs and zero provider calls.
  Artifacts are under `/private/tmp/memorii-relationship-closure-controlled.2bskKs`.
  Live Luna quality remains unmeasured. Hermes was not invoked.

## Next action

Run the documented direct A/B from a credentialed shell, then replay both
saved arms with the unchanged offline Stanza pass.
