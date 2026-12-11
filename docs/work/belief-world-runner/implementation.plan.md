# Run the source-grounded business world evaluations

- Work ID: belief-world-runner
- Work type: implementation
- Delivery fidelity: 1, local direct-class evaluator and in-memory fixture state
- Status: local implementation and verification complete. Live quality evidence pending.
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Opening graph design](../belief-world-incident-graphs/design.plan.md)
- Related WorkPlans: [Semantic target repair](../belief-world-graph-semantics/design.plan.md)
- Canonical inputs: [World replay design](../../design/belief_extractor_world_evals.md), [opening and decision design](../../design/belief_extractor_incident_graphs.md), [approved semantics](../../reviews/belief-extractor-world-evals/opening-graph-semantic-repair-approval.md), [extractor contract](../../design/entity_extraction_pipeline.md)
- Expected outputs: paired world bundles, a runnable local evaluator, source-derived fixture state, and opening/decision reports

## Contract and revision

Implement the approved family-first repository layout in `extraction_evals`
at `5397b2f49f72cfb5eec845d3c78bd3b5767834de`. Existing uncommitted product,
prompt, and eval assets are the shared input worktree. Do not overwrite
unrelated edits. Published design SHA-256:
`75a21eb8aec6942430ebac65fa85fc8edff1fa76ad50eaf4a4d35e7f6dfcd478`
and `d71ed7cbc455517612b18a646de8e3a8b9edce1cad133a49057ca5d6e9f3f1c4`.
The immutable review records exact input opening-graph hashes. The runner
operates locally through the real read-only extraction class. It has no
production writer, harness integration, storage migration, CI job, or
qualification certificate.

| Requirement | Observable product/evaluation behavior | Owner |
| --- | --- | --- |
| WER-01 | Load validated immutable source envelopes by world/language and keep expected state physically and logically separate. | [World bundle](milestones/world-bundle.plan.md) |
| WER-02 | Replay actual source→resolve→assess evidence against the learned snapshot; admit eligible outcomes, preserve receipts and offer isolated branches, historical and dispute evidence. | [Direct evaluator](milestones/direct-evaluator.plan.md) |
| WER-03 | Compare expected opening state and control outcomes to actual stages. Keep rich reference facts, unsupported qualification, and real admissions distinct. | [Direct evaluator](milestones/direct-evaluator.plan.md) |
| WER-04 | Give the same decision input the reference, learned and omitted evidence views. Report actual supported output separately from grounding, missing prerequisites, and capability gaps. | [Direct evaluator](milestones/direct-evaluator.plan.md) |

The [pre-edit binding map](entrypoint-bindings.md) records exact existing
callers and boundary roles. Controlled fixture responses are generated from
visible supported clause grammar and are not evidence of Luna/Stanza quality.
Live dispatch is an explicit local producer choice. The controlled decision
provider demonstrates the view and scorer and does not certify open-domain
decision quality. Preserve signed source semantics, concept identity,
time precision and actor/origin separation. Opening gold remains downstream
of extraction.

## Milestones and verification

1. [World bundle](milestones/world-bundle.plan.md) compiles the bilingual
   bytes and declares explicit custody and branches.
2. [Direct evaluator](milestones/direct-evaluator.plan.md) exercises the
   complete supported runtime path and evaluates all six realizations.

Both milestones passed at Level 1. The exact local candidate passed the
installed controlled run and the offline native Stanza runner in Docker.
The native result exposed an extraction-quality gap, with zero of the 38
trial-eligible opening facts admitted and no live provider attempts.
The native runner completed its mechanics with zero verification failures.
No CI workflow selects these development evals.

## Closure

```yaml
base_revision: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
reviewed_revision: local extraction_evals candidate
tested_revision: local extraction_evals candidate
tested_tree_digest: 93418e5e622703dcb9f399cd18458cf0af9f76c103893660f7cbd7af876ba469
tree_state: dirty with preexisting unrelated edits
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [catalog_validation, focused_class_and_world_tests, installed_controlled_worlds, offline_native_worlds, lint_and_whitespace, focused_scrutiny]
passed_local_jobs: [catalog_validation, focused_class_and_world_tests, installed_controlled_worlds, offline_native_worlds, lint_and_whitespace, focused_scrutiny]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable_local_development_evaluator
ci_executed_sha: not_applicable_local_development_evaluator
ci_executed_ref: not_applicable_local_development_evaluator
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable_eval_is_local
acceptance_gate_inventory: [local_level_one]
github_run_urls: []
pr_head_sha: not_applicable_local_development_evaluator
pr_base_sha: not_applicable_local_development_evaluator
merge_base_sha: 5397b2f49f72cfb5eec845d3c78bd3b5767834de
required_checks_green: true
```

The candidate digest covers the owned eval code, fixture assets, tests,
and instructions. The report separately pins the imported class, scorer,
policy, catalog, provider prompt, and examples. See the
[evaluator evidence](milestones/direct-evaluator.plan.md) for native and
controlled measurements and the [resume packet](resume.md) for the private
live command.
