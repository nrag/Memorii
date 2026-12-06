# Confirm planned assignment extraction in English and Spanish

- Work ID: luna-planned-assignment-confirmation
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete at Level 1, standing baseline retained
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Planned graphs and type specificity](luna-planned-graphs-and-type-specificity.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: frozen standing prompt at `1a32be27`, unchanged planned assignment training demonstrations, focused validation results
- Expected outputs: a reproducible paired comparison and offline Stanza replay on independent EN/ES validation notes

## Objective and completion contract

Confirm whether the planned assignment gain survives a set with six confirmed
assignments and two unconfirmed actions per language. The direct runner must
send exactly the previously measured prompt assets for each arm, use the full
fresh evaluation corpus, and replay both arms with the same Stanza settings
and graph scorer. Verify this path with a controlled provider before handing
off the live launcher. The live result is an experiment result and does not
qualify production behavior.

## Scope and constraints

The previous run recovered a complete assignment in both languages, while
English complete-graph totals fell from 5/8 to 4/8. New notes are independently
authored for validation. Prompt and demonstration construction use existing
training inputs only. Model, scorer, Stanza, and earlier corpora are fixed.
The test set and Hermes are outside scope.

## Surfaces and evidence

| Surface | Owned behavior | Verification |
| --- | --- | --- |
| Planned assignment validation | Versioned 16-note EN/ES corpus | Exact offsets, bilingual positive and negative counts, pinned digest |
| Direct comparison | `compare-planned-assignments` uses `original` and `planned-assignment-graphs` | Check both prompt fingerprints and equality to the previous live arms |
| Shell and Python launchers | `--confirm-planned-assignments` routes a single validation run and its replay | Dummy credential smoke check and installed offline replay |
| Operator docs | One command, 32-attempt limit, and report name | Shell syntax and focused checks |

Independent authoring established 16 graph-paired EN/ES notes with 12 planned
actions, 12 `assigned_to` links, and four negative controls. The corpus SHA-256
is `84fb4d2fc590a8df787dedfee1a2bf8e49a373c59e712bc1b53e5f52c43c4361`.
No sources are shared with the earlier training or validation corpora.

79 installed tests passed with warnings as errors. Both request fingerprints
match the prior live arms. Offline Stanza replay used the same assets on 16
controlled notes per arm and used zero provider calls. The controlled reports
are at `/private/tmp/memorii-planned-assignments-controlled.TkqRhO`. The live
comparison, sealed test, and Hermes were not executed during verification.

## Live result and diagnosis

The operator ran both frozen arms on the fresh validation split. English
complete graphs fell from 3/8 to 2/8 and Spanish rose from 1/8 to 2/8. The
complete assignment pattern stayed at 3/6 in English and rose from 1/6 to 3/6
in Spanish. Both arms had zero false assignments or plans on the negative
controls. Retain the standing baseline. The saved replay is at
`/private/tmp/memorii-planned-assignments.kcy7ikfu` with SHA-256
`9e8e39ca84912d432e35dbff5e5d01df72eb335ebe50b6bd7cb40d6c6ae9c29b`.

The English display candidate omitted the affirmed event, state, and link
before binding. The English calibration candidate produced the full graph
with an overlong `scheduled_for` citation. The English training demonstration
for that predicate includes the actor and scheduling lead-in. Its Spanish
counterpart cites just the action and time. A shorter quote for the English
training demonstration passed the unchanged binder in an in-memory check.
These observations motivate a new training-only comparison. They do not
establish which changes are repeatable across provider draws.

## Next action

If authorized, test English training edits for citation scope and confirmed
responsibility separately, with the standing control and an EN/ES validation
comparison before selecting either edit.
