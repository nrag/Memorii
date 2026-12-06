# Repeated event anchors and standing relationships

- Work ID: luna-event-anchors-and-standing
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete at Level 1 for experiment setup
- Coordinator: Codex
- Created: 2026-12-05
- Last updated: 2026-12-05
- Parent WorkPlan: [Relationship demonstrations](luna-relationship-examples.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: `extraction_evals` at `be0df0cf`, the checked-in relationship training demonstrations, and the prompt contract
- Expected outputs: Two isolated direct Luna variants and a shared offline replay report

## Objective

Provide a direct comparison that measures whether instructions for a unique
repeated-verb anchor or examples of standing relationships improve separate
failure families.
Use the event-span prompt and the 16 demonstrated examples from the selected
relationship baseline as the shared comparison arm.

## Completion contract

Verify that the direct runner constructs all three arms, with an identical
control fingerprint and one deliberate input change in each candidate. Check
the new EN/ES training graphs with the production transport adapter and binder.
Verify that the replay checks arm identities, uses the existing scorer and
Stanza settings, and makes zero provider calls. Record controlled and live
evidence separately. Live selection and final test are subsequent activities.

## Scope

The direct comparison and its offline replay are in scope. Production prompt
promotion, Spanish typing, citation trimming, Hermes, and the final test split
are outside this experiment. Live scoring follows controlled verification.

## Constraints and invariants

Only training examples inform the prompt and demonstrations. The frozen
validation notes measure both changes with the same schema, scorer, source
validator, Stanza settings, and one-attempt transport.

## Sources of truth

The [prompt contract](../../design/prompt_contracts.md) governs prompt and
schema handling. The [direct-runner instructions](../../../evals/source_extraction/README.md)
define the comparison and the committed relationship arm supplies the exact
control fingerprints. The holdout manifest and hashes establish run identity.

## Identity and changed surfaces

| Surface | Identity and owner | Verification |
| --- | --- | --- |
| Shell launcher and direct runner | `compare-event-anchors-and-standing` and matching replay are direct eval commands | Fake launcher routing and installed offline replay |
| Prompt comparison registry | `repeated-event-anchors` and `standing-relationship-examples` name the two input treatments | Request fingerprints and manifest arm digests |
| Training asset and loader | `standing-relationship-demonstrations.training.json` owns paired supplemental training sources | Production adapter, source binder, and validation disjointness test |
| Comparison checks | `test_event_anchor_and_standing_comparison_preserves_control_and_replays` covers the request and artifact chain | Installed pytest with warnings as errors |
| Documentation | README and this plan describe the eval and record evidence | Cross-check commands and outputs |

No production entrypoint, persisted schema, or benchmark corpus changes.

## Progress and decisions · 2026-12-05

- A controlled replay of the existing repeated-verb training pair rejected a
  performer and completion when their evidence used an ambiguous bare verb.
  Full event anchors passed in both languages. The cached Stanza model gave
  identical coordination structure for affirmative and disjunctive Spanish
  training controls and misparsed the second event in the English training
  note. Use a prompt rule for disambiguation and retain source validation.
- The standing variant adds paired examples of a standing function beside a
  dated completion or an uncertain occurrence. The four source units are
  authored as supplemental training data. The prompt builder only loads
  training assets.

## Evidence and review

- On the final working tree over `be0df0cf`, 73 installed direct extraction,
  replay, and binder checks passed with warnings as errors. The control's full
  prompt fingerprint matches the saved live baseline. The anchor candidate
  changes only system instructions. The standing candidate changes only
  demonstration messages. All four new examples bound successfully and are
  disjoint from validation inputs.
- The shell launcher routed controlled requests to the correct workflow and
  corpus. Its installed Stanza replay processed 16 controlled notes per arm
  with the same model assets as the live baseline and zero provider calls.
  Final evidence is in `/private/tmp/memorii-event-anchors-standing-final.u6X3Vm`.
  Comparison SHA-256 is
  `52b571049e0b497c62e0eea72d49322eb753f35955d0879511e83e815b42db00`.
  Replay SHA-256 is
  `264914ea0ebc4e63244565924568adf086bdf088af118fe485189a09a28e9b1d`.
  The digest of the sorted changed executable, test, and fixture file bytes is
  `48a2cc2681230ce4c98f3c532ea8f3620984cc4ee801a3fe7cbfb5bc56473c8a`.
- A broader run also found 18 failures in existing mocked class and E2E
  launcher tests. Mounting the exact `be0df0cf` launcher reproduced all 18.
  These tests expect previous open-graph launcher settings and are outside the
  direct eval route. No real E2E run took place.
- Independent review found one training representation error. The uncertain
  clause now retains the second `Atlas` occurrence without a new edge or
  state in both languages. The reviewer confirmed the fix and the live cap of
  up to 48 attempts. `remaining_validated_p1_p2: []` for this eval setup.

## Live validation result

The saved validation comparison at
`/private/tmp/memorii-event-anchors-standing.b7jvijmc` processed 16 Luna calls
per arm. With the shared Stanza replay, complete graphs were 4/8 EN and 4/8 ES
for the control, 5/8 EN and 3/8 ES for the original anchor variant, and 6/8 EN
and 7/8 ES for standing examples. The anchor variant recovered the second
performer and completion in both languages and regressed elsewhere. The
standing arm preserved all passes from both runs of the old baseline and
fulfilled both standing relationships in each language. No Hermes or final
test execution took place.

## Next action

Use the standing arm as the provisional control for the
[field-level anchor comparison](luna-repeated-event-binding.implementation.plan.md).
