# LLM-IE whole-document revision comparison

- Work ID: llm-ie-evaluation
- Work type: implementation
- Delivery fidelity: Level 1, direct Docker benchmark
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent WorkPlan: [Luna demonstration comparison and Stanza citation replay](luna-examples-and-stanza-citations.implementation.plan.md)
- Related WorkPlans: [Direct Luna comparison](luna-workflow-comparison.implementation.plan.md)
- Canonical inputs: LLM-IE 1.4.3 wheel, current few-shot system and examples, frozen 16-note holdout, existing source binder and scorer
- Expected outputs: isolated Docker image, direct draft/revision benchmark, offline execution evidence, operator command, and live-run error analysis

## Objective and completion contract

Run the real LLM-IE whole-document revision workflow with the same Luna
request for the initial draft. Capture draft and revision from a shared
initial call. Score both through the same exact source binder and graph
scorer on identical notes. Preserve arbitrary type labels, source language,
exact citations, and event-state fields. Report quality deltas by language
alongside per-stage provider attempts and latency.

Pin and install LLM-IE inside a separate local Docker image. Exercise the
paired paths against the actual installed toolkit with controlled responses.
Keep credentials private in the operator's shell for live quality evidence.

## Scope and ownership

The `codex/bilingual-source-extraction` worktree is at `592a0c26` with
pre-existing extraction work. The implementation delegate owns the eval
adapter and tests. The coordinator owns the Docker launcher, documentation,
case analysis, and installed verification. This pilot uses LLM-IE's raw
draft/revision output and a graph-specific review instruction. Sentence
chunking, pairwise relation extraction, and production changes are outside
scope. The experiment runs at the direct class boundary with Hermes deferred.

## Error analysis of the live few-shot result

- The candidate plus Stanza passes 6/16. Among the ten failures, both rail
  cases omit their action mention, leave `performed_by` dangling, and omit
  `target`. Spanish also loses the completed state. The candidate example
  swap removed all completed-action, `performed_by`, and `target`
  demonstrations. Preserving event coverage is a targeted follow-up test.
- Nine failures still have a type mismatch. Correcting types alone would
  recover the English committee and Spanish farm-machinery notes. The latter
  is an exact-label disagreement between `conveyor_belt` and `conveyor`.
- Three expected edges fail on predicate representation: both art notes use
  `located_at` where the test expects `located_in`, and the Spanish film note
  uses `basis_for` with inverse endpoint order. The film otherwise passes its
  other checks. Any equivalence used in a later experiment must preserve both
  meaning and direction.
- The Spanish committee and English footbridge still have longer trailing
  evidence. Both footbridge notes propose an extra reserve mention. Current
  article-only normalization neither trims trailing context nor changes
  proposals. Keep source scope checks and strict scoring in follow-up tests.

## Verification and results

- Built the isolated image with the PyPI LLM-IE 1.4.3 wheel pinned at
  `747043eb...` and pinned dependencies. The final local image manifest list
  is `b6829e38...`.
- The installed toolkit ran all 16 bilingual notes in network-disabled Docker
  with controlled responses. It made 16 draft and 16 review calls to the SDK
  seam. Two synthetic rail drafts had missing source-bound event references
  and passed only after the scripted revision. This verifies the binding and
  paired benchmark mechanics. It supplies no live quality result.
- The controlled report at
  `/private/tmp/memorii-llm-ie-evals.VLYc6s/llm-ie-comparison.json` hashes to
  `37beebf446f0201f3a114c6121193db044654c2256995d3ac7f06769510bb523`.
  Initial prompt, schema, demonstration, and note fingerprints match the
  candidate live few-shot run. The exact scorer retains AST digest
  `6b96f334...`.
- The coordinator's focused source-tree check passed 34 tests with warnings
  as errors. Ruff, shell syntax, and diff checks passed. Independent focused
  review had no actionable issue. `remaining_validated_p1_p2: []`.

## Next action

Run the live paired benchmark through the credentialed operator shell.
Compare paired draft and revision cases before comparing either arm with a
Stanza-adjusted prior result.
