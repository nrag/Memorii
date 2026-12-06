# Compare future assignments and contextual entity typing

- Work ID: luna-assignment-and-typing
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete at Level 1 for experiment setup, live scoring pending
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Repeated event binding](luna-repeated-event-binding.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: standing prompt frozen at `1a32be27`, original extraction training data, contextual EN/ES training demonstrations
- Expected outputs: two independent variants with a shared control, scored separately on the regression and focused EN/ES validation sets

## Objective and completion contract

Provide a direct live comparison for a future assignment instruction and an
independent contextual typing demonstration change. Verify that control and
candidate requests differ only at their intended inputs. Verify source
binding with training cases, freeze the fresh evaluation independently,
and replay both validation comparisons with the existing Stanza scorer.
Record controlled and observed live results separately. Only live repeats
can support choosing a candidate.

## Scope and invariants

The existing event-integrity validation split is the regression check.
It has no planned actions and no assignment links. The focused validation
split contains eight EN/ES pairs, with two positive future assignment pairs,
two negative pairs, and four contextual typing pairs. It was authored
independently of the prompt changes and has its own frozen SHA-256
`94622c64b473e54750fc0057d541ce112cd3a3deb6d725b5419a9f1c7ea1a9df`.
Prompt work uses training data. Leave the final test, Hermes, production
extraction, response schema, and exact scorer outside the experiment.

## Decisions and changed surfaces

| Surface | Behavior | Evidence |
| --- | --- | --- |
| Direct prompt registry and runner | `future-assignment-rule` restores one existing system instruction, and `contextual-entity-types` extends the training messages only | Exact standing control and per-arm request comparison |
| Training asset | Four demonstrations of noun sense and category specificity | EN/ES split and source binder verification |
| Focused validation corpus | Independently authored, versioned labeled graphs | Exact source offsets, bilingual inventories, and known corpus digest |
| Shell and key prompt | Run `compare-assignment-and-typing` and its offline replay on both validation corpora | Routing checks, installed runner, and Stanza replay |

## Progress and evidence

- The frozen prompt and its one-shot final test were committed before change
  construction. Confirmed assignments bound in the original EN/ES training
  controls. Conditional controls emitted no assignment, and all four new
  typing demonstrations bound through the production source validator.
- The two candidate arms were frozen before inspecting metrics on the focused
  corpus. The shared control reduces the first comparison pass to 96 provider
  attempts across both validation suites. Replicate a candidate with a
  promising result before promotion.
- 77 focused installed tests passed with warnings as errors. Both controlled
  comparisons used the exact frozen standing control and the same response
  schema. The assignment arm's system SHA-256 is
  `f15d86bafa524eb8c3d3b125efb8a213f550c9d15c46163142974281d20cdc35`.
  The typing arm's demonstration SHA-256 is
  `6aca6b3cb8db6164f4a853576d0649edeb3f474de53128a196b35fb76fe961cb`.
- The real Stanza replays processed 16 controlled notes per arm per suite on
  the same model assets as the standing run with zero provider calls. The
  evidence is under `/private/tmp/memorii-assignment-typing-controlled.YRq0I0`.
  No live key is present in the agent environment. No final-test or Hermes
  execution took place.

## Next action

Launch `run_relationship_validation.py --assignment-typing` in the operator's
Terminal and compare the resulting EN/ES live reports after Stanza.
