# Recovering over-budget world notes

- Work ID: decision-pilot-recovery
- Work type: debugging
- Delivery fidelity: Level 1, manual local trial only
- Status: complete
- Coordinator: main thread
- Created: 2026-12-15
- Last updated: 2026-12-15
- Parent WorkPlan: decision-pilot.plan.md
- Related WorkPlans: None
- Canonical inputs: synthetic training files and the private incomplete report
- Expected outputs: diagnostic, bounded note repair and verified partial continuation

## Incident, reproduction and completion contract

The first live Mac run stopped after two completed OpenRouter requests and zero scored decisions. The single view consumed 210 words. The three views exceeded their aggregate 210-word cap according to the user's terminal. The invalid reply was never stored. The old report is /private/tmp/memorii-vineyard-replay/decision-live.393vpj7o/comparison.json (SHA-256 dd1a08fac4bdaf30dad8132e914f6c95fbdcf76324096bab1b52be874341d7e9). Its 2 paid attempts cost $0.0009691. The user controls future live execution.

## Hypotheses and experiments

| Cause | Expected discriminator | Result |
| --- | --- | --- |
| Auth, provider or truncation | Non-completed gateway response | Disproved. The second reply reached local schema parsing. |
| Incorrect count, names or IDs | A different local exception | Disproved for this incident by the terminal line. |
| Excess note lengths | 211 synthetic words distributed 71/70/70 fail where 210 pass | Confirmed on the original frozen candidate. Both wire hashes reproduced. The saved report lost the reason and only retained the successful first output. |

## Root cause and strategy

The writer receives a word target. The token cap does not enforce it. The original strict parser rejected an overlong aggregate then discarded the precise error. There was no continuation path. Short synthetic responses never exercised this boundary. Keep the 210-word contract, exact evidence and all six scores unchanged. Reuse only compatible accepted requests, account every old charge, and use a bounded compact rewrite of the same inputs on overflow. No truncating claims, publishing guesses, agent, key access, paid traffic or product changes. Preserve original reports. Do not claim model quality from controlled replies.

## Evidence and review

Read parent, debug-problem, plans and prompt contracts. Base bc2816c1 plus the frozen local pilot (c6fb8603 aggregate), with the same unrelated files excluded as in parent. A single separate writer owns the isolated compact prompt registration. Coordinator owns runner, recovery, tests, documentation and verification. Review on frozen files only.

## Progress

The inherited-model worker registered only the isolated compact contract and proved all three original digests unchanged. The coordinator reproduced the old failure, introduced diagnostics and pinned prefix replay, and repeated the 211-word probe. It now records the actual count, ceiling and cause. One opt-in shorter response per overflowing write uses the original inputs, with the same state validator, model and token cap. Prior charges and rejected calls count toward the threshold and call ceiling. The manual pilot has a pinned resume wrapper.

Local CLI reproduction with the exact prior archive, an injected opener and a synthetic key reused the approved 210 words unchanged. The usual path made 20 simulated new calls. Triggering every remaining ordinary overflow took 24 simulated calls. The original file digest was unchanged. No responses from that rehearsal were saved as provider evidence.

## Review scope

The standalone pilot delta includes run.py, offline.py, contracts.py, summary.py, the local compact contract, experiment README, personal command wrapper and linked plans only. No shipped runtime bindings apply. Review focuses on fail-closed continuity, cost and equivalent note constraints. Scoped verification uses the shared interpreter, controlled replay, identity checks, Ruff and Pyright. Existing neighboring changes remain excluded.

## Review disposition

The targeted correctness reviewer found no defect in the pinned recovery path. The test reviewer identified a confirmed Tier 2 missing malformed compact test (Not applicable, changes_required, verification) and a digest test that changed two factors (Not applicable, follow_up, verification). The new negative controls isolate the digest, then separately verify a rejected 211-word update followed by a malformed compact response causes exactly two calls, two different recorded causes and no state acceptance.

## Closure

On bc2816c13d0e582e589efd4fb616e02b74f8dc76 plus the isolated pilot files, candidate aggregate 394c3e841b0c53e806f332a519e2c5c175e88f1d9993a983fbbe4784d322f2e3 (parent hashing procedure), 2026-12-15. The direct offline launcher passed in 1.36 seconds. Ruff, Pyright, identity hygiene, shell syntax and pin verification passed. Controlled CLI replay from the original report preserved all prior receipts and the prior accepted view at the budget boundary. Earlier provider charges are included. Prompt and score identities match. The capped cases used 20 and 24 new simulated calls. No score or provider success is inferred. No production callers, shared gates or CI changes apply. Original file retained. Rollback is to omit opt-in repair and resume flags.

- remaining_validated_p1_p2: []
- Next action: None for offline correction. User controls live resumption.
