# Diagnose governed continuation scope

- Work type: debugging
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Baseline: `9560602b4356192cac24e5837c57ca3313bf0cdc`
- Coordinator: Codex
- Parent: [Governed live implementation](governed-live-certification-implementation.plan.md)

The installed controlled seed 19, replicate 0 ran original scenarios 0
through 8. Scenario 9, `abandoned_then_resumed_work`, stopped on its first
action graph audit. The protected response carried a denial. An isolated
installed scenario reproduced `source scope is unavailable` during canonical
cohort resolution. The retained action finalized with distinct task, session
and user scopes. Its fixture assigned the graph reader only the task scope.
The same fixture supplied action-delivery ingress for continuation, while
its graph session resolver recognizes a separate graph ingress.

The competing hypotheses were page capacity, a cursor or grant expiry, an
incorrect protected graph policy, and inconsistent host scope. The failing
request was a fresh page for one source with a current grant. Its exact
retained finalization and the repeated cohort rejection identify host scope
as the cause of the first failure. The protected reader keeps its scope
checks. The fixture change enrolls action sources with the task-only scope
used by the runtime action integration and binds continuation to that task's
current registered graph ingress.

The repository-owned issuer now projects the authenticated action scopes
through the same typed scope adapter as retention. It rejects a graph or
continuation scope that cannot read the retained action before creating a
signature. The installed consumer rechecks the same condition before opening
a store. The focused test covers both bad graph and bad continuation grants.
The original source observations, queries, judges and policy remain fixed.

[First controlled failure](/private/tmp/memorii-control-full-replicate.sxug3cy2/proof-ihb7bu97/matched.stderr)
[Isolated denial](/private/tmp/memorii-v8-action-graph-repro-9560602b-b.log)
[Corrected isolated run](/private/tmp/memorii-v8-action-graph-corrected-9560602b.log)

## Next action

Run the unchanged continuation scenario through the protected installed
publisher with the corrected scopes and verify its original checkpoints.
