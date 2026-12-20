# Standard indexed conversation retrieval

- Work ID: indexed-context-design
- Work type: design
- Delivery fidelity: 2, direct class
- Status: complete
- Coordinator: Codex
- Created: 2026-12-20
- Last updated: 2026-12-20
- Parent WorkPlan: None
- Related WorkPlans: longmem-transfer.plan.md
- Canonical inputs: specification 10.6, storage 1.4, prompt contracts, message retrieval ownership
- Expected outputs: retrieval_first_memory.md, standard indexed retrieval section

## Objective and completion
Users need both approved discovery indexes in ordinary retrieval and bounded
context for answers. Freeze one direct workflow and review the following matrix.
User requested no hidden switches. No native grant expansion, tuning, Hermes,
graph changes, production rollout or CI changes.

## Requirements, attacks and evidence
R1 Both indexes by construction per authorized history. Prove independent
hits, zero hints, low confidence, stale scope, rejected occurrence, missing
provider and unchanged raw access. R2 Retain focused ranking and bounded
conversation neighbors. Prove no future or cross-session leak, equal times,
duplicate positions, oversized text, stable replay and seed retention.
R3 Explicit reader identity, same evidence, bounded retry, no cache mixing
or silent raw run. Prove through controlled direct transport on Python 3.12.
No quality claims or new live authorization. No persisted product changes.

## Existing system, decisions and scope
8f057427 plus local reader work (tracked diff SHA256 4096e9c1440cfadbe85f8aaf3c52bae65fe781c3fc6d00995c18ec8194c1a6d6,
untracked file inventory SHA1 5e4278927bc62c39202eecfd24218c46fb3327c4).
Mapper preflight confirmed historical transfer bypassed both hints. Reuse
publish and verified_hints instead of a second store. Prefer explicit session
authority over text or timestamp heuristics. Explicit reader choice avoids
unmeasured automatic routing. Revert new composition to roll back. Frozen
controls stay distinct. No new schema, prompt, registry or gate. Identity
ledger permits behavioral names, model versions and numeric limits only,
reject experiment coordinates in symbols, command names and serialized keys.

## Review and progress
Direct path specified. Feasibility follows existing projection and ranking
classes and prior bounded packet experiment. Review scope is the new section
against its governing boundaries. No active writer.

## Review reconciliation
Initial SHA256 c21cfe75. Spec auditor confirmed scope ambiguity, test reviewer
confirmed missing proof, correctness reviewer independently identified the
same proof. No product findings. Require same-session generation and replay
of over 24 turns, including outside-pool gap resolution and introduction,
wrong-session rejection, unchanged ranked pool, common reader/grader inputs
and unchanged control bounds. No other scope or authority changes.

## Next action
None. Final review 3192c5766659d68bce30dae71613b5302589f05b10349ed0a20bd2f6a183deab.
Spec, correctness and test reviewers independently cleared the revised design.
Reconstructed obligations match R1 to R3. No new durable names, workflow pins
or remaining validated design gaps for this scope. Implementation is separate.
