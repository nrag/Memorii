# Add semantic juries to saved belief world evaluations

- Work type: implementation
- Delivery fidelity: 1, local synthetic evaluation
- Status: locally implemented and verified. Hosted tuning and human-reviewed calibration pending.
- Parent: [Jury design](design.plan.md)
- Baseline: `extraction_evals` at `5397b2f49f72cfb5eec845d3c78bd3b5767834de` plus local world runner and reports.

The new CLI is opt-in and grades a file written by the existing world
runner. It requires no Luna credential. Sources and candidate projections
are the only case inputs to OpenRouter. The new jury report owns no
production identity or authority. The private calibration labels and
the existing deterministic scorer stay on the caller side. Changes are
confined to new evaluator artifacts and documentation.

| Slice | Sole writer and evidence |
| --- | --- |
| Source projection | Test reviewer delegated as projection writer. Existing saved world summaries, reduced allowlisted fields and a recursive citation mutation. |
| Rubrics | Spec reviewer delegated as prompt author. 24 substantive prompt variants with bilingual training examples. |
| Calibration data | Correctness reviewer delegated as independent case author. 48 provisional verdict rows for separate synthetic businesses. |
| Transport, jury report and integration | Coordinator. Realistic controlled response shapes, failure mutations, source preflight, count reconciliation and saved report execution. |

## Verification

- The installed Memorii direct class and world/jury suites passed 165 tests
  with Python 3.12 and warnings as errors. Ruff and Git whitespace checks passed.
- Both saved world reports produced 48 complete simulated panels and 144
  valid votes each. The full training A/B produced 288 simulated votes and
  48 dimension/model/language comparisons. The separate calibration suite
  produced 144 simulated votes. These runs made zero OpenRouter requests.
- The implementation review reproduced an overlap between selected training
  and calibration files. The corrected CLI checks both selected partitions
  before requesting credentials or preparing packets. The independent
  reviewer reproduced rejection with both identical and renamed duplicate
  sources, and found no residual P1 or P2 in the reviewed change.
- Prompt explanations and examples are authored initial variants.
  Both labeled corpora have 48 rows with provisional assessments. The held
  calibration set is independent of the training and few-shot source text.
  An OpenRouter environment key was unavailable. Live vote quality, empirical
  training selection, and human label agreement remain unmeasured.

```yaml
base_revision: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
reviewed_revision: local extraction_evals candidate
tested_revision: local extraction_evals candidate
tested_tree_digest: 0b428c0a8d1c2b3a9355e8904d32ad634ca3924c02c964f6c53cbb9144dd3be9
tree_state: dirty with preexisting shared world and extractor changes
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [direct_class_and_jury_tests, saved_world_panel_smoke, training_panel_smoke, calibration_panel_smoke, focused_independent_review, lint_and_whitespace]
passed_local_jobs: [direct_class_and_jury_tests, saved_world_panel_smoke, training_panel_smoke, calibration_panel_smoke, focused_independent_review, lint_and_whitespace]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable_local_eval
ci_executed_sha: not_applicable_local_eval
ci_executed_ref: not_applicable_local_eval
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable_local_eval
acceptance_gate_inventory: [level_one_local_implementation]
github_run_urls: []
pr_head_sha: not_applicable_local_eval
pr_base_sha: not_applicable_local_eval
merge_base_sha: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
required_checks_green: true
```

## Next action

Collect hosted training A/B evidence using the private OpenRouter credential
in the invoking shell. Freeze selected prompts before scoring independently
reviewed calibration examples.
