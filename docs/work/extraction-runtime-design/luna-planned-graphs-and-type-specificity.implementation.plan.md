# Compare planned assignment graphs and type specificity

- Work ID: luna-planned-graphs-and-type-specificity
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete at Level 1 for experiment setup, live scoring pending
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Future assignments and contextual typing](luna-assignment-and-typing.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: standing prompt frozen at `1a32be27`, original extraction training labels, source-grounded bilingual type training
- Expected outputs: shared exact standing control and two isolated examples-only candidates on focused EN/ES validation

## Objective and completion contract

Verify that the two direct A/B comparisons share the selected standing prompt
and differ only in which four training demonstrations are appended. Verify
that the new examples pass the production source binder, the focused workload
uses the frozen validation inputs, and all three arms are scored through the
same offline Stanza replay. Live scores follow operator execution. The
comparison is Level 1 and does not qualify production behavior.

## Scope and invariants

The planned graph arm reuses the original completed-versus-future and
offered-versus-confirmed training pairs. It shows the event's own `planned`
state and the `assigned_to` edge to an existing actor ID. The specificity arm
adds independently authored training contrasts for the purpose of a permit or
request, incidental descriptors, and a request with no supported subtype.
The registered prompt and response schema are fixed. The existing scorer,
validation corpora, and Stanza scope and punctuation settings stay fixed.
The final test and Hermes are outside this experiment.

## Surfaces and verification

| Surface | Owned behavior | Check |
| --- | --- | --- |
| Training assets | Two pairs per arm, each with EN/ES members and source-bound graphs | Exact source references for assignment examples, validator acceptance, and validation disjointness |
| Direct comparison | `compare-planned-graphs-and-type-specificity` with `planned-assignment-graphs` and `type-specificity-examples` | Exact control digest and per-arm requests |
| Shell and user launcher | `--focused-graph-types` launches just the focused EN/ES corpus | Secret forwarding, output routing, and actual offline replay |
| Test and operator docs | One command and focused comparison evidence | Installed pytest, shell syntax, and diff checks |

## Evidence

- 78 installed tests passed with warnings as errors. The production adapter
  and source binder accepted all eight new demonstrations. The assignment
  sources match the existing training cases. Both sets of demonstrations are
  disjoint from the focused validation sources.
- The controlled requests matched the previous standing prompt, response
  schema, examples, and provider settings. Only the demonstration digest
  changed for each candidate. The assignment digest is
  `8374a0d581d42a1766116482e6184d0645745c5e6fca2485505b5cf9500e4307`
  and the typing digest is
  `e014730f21bed4d69feba3543386949760682b68ff9e7b02580617a814746619`.
- The actual offline Stanza launcher processed 16 controlled notes per arm
  with the prior model assets and zero provider calls. Reports are under
  `/private/tmp/memorii-planned-graphs-type-specificity-controlled.mogPH9`.
  Launcher probes verified the selected corpus and key forwarding to live
  only. No live Luna, final test, or Hermes execution took place.

## Next action

Run the focused live comparison and assess the planned assignment graphs,
type specificity, and paired English complete graphs independently for each
candidate.
