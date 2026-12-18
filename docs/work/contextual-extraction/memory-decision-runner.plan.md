# Direct memory decision comparison

- Work ID: memory-decision-runner
- Work type: implementation
- Delivery fidelity: Level 1, local reversible research
- Status: complete
- Coordinator: primary thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: memory-decision-experiments.plan.md
- Related WorkPlans: memory-contribution.plan.md, single-reply.plan.md
- Canonical inputs: docs/design/memory_decision_experiments.md, frozen direct pilot and retention archive
- Expected outputs: evals/source_extraction/memory_decisions/, run_memory_decisions.sh alongside it and this plan

## Objective
Implement all five paired experiments behind one opt-in local command and prove the collection path offline before the user runs paid work.
## Completion Contract
Check saved evidence and arithmetic, exercise all branches with controlled named replies including failures and cost accounting, validate blind review, check scripts and complete focused review. Provider results, transfer and rollout remain separate.
## Scope
Vineyard only, 25 shared messages and two alternative endings. Two synthetic history replacements. No other worlds, agent, live run by the implementer, storage or production changes.
## Constraints And Invariants
Frozen strict score and existing registered prompts. Isolate evaluation from collection. Source availability, typed replies, approved evidence and notification value are distinct. No action execution.
## Design Baseline
Approved docs/design/memory_decision_experiments.md SHA256 6a7a926aecc9d184954b209bc328c22c7f2cbf6a3d0cfcbe33570e914f3f2f14. All six requirements from parent. No semantic changes.
## Sources Of Truth
AGENTS.md, .agents/PLANS.md and implement-design. docs/design/{memorii_spec,prompt_contracts,semantic_temporal_retrieval,latent_graph_simulator}.md, docs/IMPLEMENTATION_RULES.md, direct decision_pilot code and tests. No public or persisted contract changes.
## Current State
Base codex/extraction-recovery bc2816c13d0e582e589efd4fb616e02b74f8dc76. All prior uncommitted code, documentation and user edits excluded. Staging in /private/tmp/memorii-decision-compare.fKZ1eDBc. Archive /private/tmp/memorii-vineyard-replay/retention-live.a2gqye71/comparison.json pinned to db98879713537ed087cde8ecc8dbe5ba202d58d9e7ec0e38d95ad2d6b73af856.
## Assumptions And Open Questions
Use single named structured response for both tasks. A small research gate can refuse to advance if arbitrary writer prose is ambiguous. Effectiveness requires new replies and later transfer. No approval to dispatch.
## Milestones Or Experiments
One bounded direct experiment with gated collection, replay, evaluation and offline review.
## Requirement Coverage Ledger
| Requirement | Implementation | Tests | Other evidence | Status |
| --- | --- | --- | --- | --- |
| R1 retrieval | windows and retrospective | two newest, direct parents, forks, availability | archived ranked and recent | verified |
| R2 time | exact minute views | offsets, boundaries, separate seals | frozen timing substitution | verified |
| R3 decisions | ordinary, timed, writer and state | positive, denial, wrong item and speaker | paid path simulated | verified |
| R4 review | attention_review | repeats, silence, expansion, partial review | no hidden arm | verified |
| R5 selection | paired report and spend stops | gains, losses, ties, unknown cost | no final architecture claim | verified |
| R6 isolation | registered calls and receipt replay | invalid lookup, duplicate, malformed, resume, refusal | script and input pins | verified |
## Change Map
Sibling direct driver, selector, separate scoring, activity gate, attention review, evidence report, tests and instructions only. Reuse unchanged retrieval, prompts, transport, typed schemas and scorer. No new domain service, adapter, persistence, transactions, production configuration, deployment or CI.
## Identity And Coordinate Hygiene
Behavioral filenames, settings, tests and wire keys only. No plan labels as identifiers. Existing YAML prompt IDs and versions stay unchanged. No migration identities, exceptions or new generated registries. Scan reports at the existing save boundary and run repository identity checks.
## Change Impact And Verification Closure
Source transcripts to windows to observation or tracking to registered contract, forced structured reply, typed validation, sealed measurement, offline report. PR gates workflow uses package Ruff, identity and Pyright. No direct CI lane for this local sibling. Local checks only. Prior failures include unbounded recovery and partial provider replies. Never replace the earlier archive.
## Production Entrypoint Bindings
production_entrypoint_bindings: none. No production or persisted behavior. Local launcher invokes the package and uses Pilot.call through SingleReplyReader and the direct gateway. Only explicit live mode reads a private key. No production adaptation.
## Migration, Rollout, And Rollback
No migration. Launch separately, rollback by using the untouched earlier launcher. Keep every private run in its own directory.
## Delegation And Cost Ledger
Coordinator owns integration, runner and tests. Default available workers writer_gate and attention_review delivered disjoint evaluator modules and checks. Independent read-only comparison_tests completed preflight and focused review. No model overrides. No paid calls.
## Progress Log
2026-12-16. Located active worktree, checked parent design, current direct pilot, local gates and frozen evidence. Selected one implementation boundary.
2026-12-16. Verified the 34 archived pilot scripts, registered contracts, 198 readings and saved decisions against their original digest. Recovered 28 of 30 question evidence sets using four older slots. All eight positive decision witnesses and the signed condition are visible. Corrected 13 exact minute errors on copies, 14 to 3 clock-error verdicts and unchanged 24 hits / 19 clean in 88.
2026-12-16. Integrated staged collector and two independent review surfaces. Controlled $0.0001 replies exercised all 35 distinct sends plus 3 retries, clean-reader early stops, initial and extended writer failures, empty writer reuse and a restart after 30 successes. 32 checks passed in 2.702 s on Python 3.12.16. Focused freeze 4d9ed5e47ad6f21cfdb08245e07651aa8ac129aaadbcc999f33f8c665b5a53ab, aggregate of shasum -a 256 memory_decisions/*.py run_memory_decisions.sh. Independent targeted review requested.
2026-12-16. Confirmed and fixed two review findings. Final aggregate a803c93dc48c6955fa006f313b3df1cef6ac24f23d36afd4cd117c7a263d2166 reproduced in the extraction checkout. Shell launched from /private/tmp. Offline report /private/tmp/memorii-vineyard-replay/decisions-offline.qn5i7d15/comparison.json. Verified blind grade import with synthetic uncertain labels against 130 historical actions and 24 controlled actions in separate temporary folders. Original score and archive bytes unchanged.
## Evidence Log
Archive script set is sensitive to new Python siblings in decision_pilot. Use a separate package. Direct threshold and response ledger must precede each new send.
## Verification Commands
Use shared .venv Python with -B -P, package unittest discovery, shell launcher offline, controlled gateway, targeted Ruff and Pyright, identity checks. Record results on completion.
From the extraction worktree root (bin is the shared checkout's .venv/bin, PYTHONPATH contains absolute memorii and evals/source_extraction paths), all exit 0 on macOS. No test selection changes.

```bash
p=evals/source_extraction
bash -n "$p/run_memory_decisions.sh"
"$bin/python" -B -P -W error -m unittest discover -s "$p/memory_decisions" -t "$p"
"$bin/ruff" check --no-cache "$p/memory_decisions"
"$bin/pyright" --pythonpath "$bin/python" "$p/memory_decisions"
bash "$p/run_memory_decisions.sh"
cd memorii
"$bin/python" -B -W error -m pytest -q -p no:cacheprovider tests/unit/tools/test_identity_hygiene.py -k vineyard
"$bin/python" -B -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json
```

Python 3.12.16. All 33 local checks passed in 2.887s, 19 identity regressions passed and 158 unrelated tests deselected. Ruff 0.17.6, Pyright 1.1.414 and identity scan clean. PR static-analysis runs Ubuntu Python 3.11 with full package lint, identity and type checks. New sibling is outside package coverage. No CI, live benchmark or broad release gate claim. Supplemental CLI review smoke used the registered run entry after a direct helper probe lacked task registration. The actual entrypoint handles registration.

## Decision Log
Maintain strict scorer, first five independent writer windows before three more, stop before state reads on failed gate. Always produce blind review of completed arms.
## Review Log
Preflight test review verified Pilot.call has a higher ceiling and does not retain these outputs. Confirmed, implement tighter dispatch guard and save complete result in _record_result. Preserve diagnostic hit but invalidate pass on nonempty lookup.
Independent focused review identified two P2 changes_required items, reproduced by the coordinator. Tier 1 runtime behavior allowed a correct quote to mask a different dependent event, stale occurrence or unsupported completion. Bound the whole event to the reviewed source or explicit evaluation reference. Tier 2 recovery allowed a child report before a resume claimed its parent. Suppressed incomplete children while the parent remains eligible. Added regression cases, verified targeted delta review with four passing checks and both independent reproductions closed. remaining_validated_p1_p2: []
## Blockers And Limits
No user decision needed. Level 2+ operational hardening and release review out of scope.
## Next Action
For new model evidence only, user can invoke bash evals/source_extraction/run_memory_decisions.sh --live from this checkout.
## Outcome And Retrospective
Locally verified as an opt-in direct prototype. No provider quality claim. The semantic evaluator checks pinned example answers only after sealing, and unfamiliar wording can conservatively block the activity reader. Strict scores remain authoritative and blind usefulness labels are optional, separate and unadjudicated.
