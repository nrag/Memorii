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
a store. Graph readers must cover the retained scopes. Continuation must
match the exact retained action axes used by its protected projection. Tests
cover the graph denial and both missing and extra continuation axes.
The original source observations, queries, judges and policy remain fixed.

[First controlled failure](/private/tmp/memorii-control-full-replicate.sxug3cy2/proof-ihb7bu97/matched.stderr)
[Isolated denial](/private/tmp/memorii-v8-action-graph-repro-9560602b-b.log)
[Corrected isolated run](/private/tmp/memorii-v8-action-graph-corrected-9560602b.log)

On `e5c64993`, the installed issuer verified all 25 corrected grants and
rejected the old action graph scope before signing. The 51 focused tests and
the complete Static Analysis commands passed. A protected handoff also
reconstructed all 25 scenarios' scoped and graph authority from signed public
scenario files and rejected a substituted file digest and source coordinate.
On `9560602b`, the corrected scenario completed the shared runner. A field
name error in the scratch printer lost that run's judge summary. The same
unchanged original scenario passed on the installed `e5c64993` wheel. The
protected reader resolved the unique active branch with one exact action
citation and every ingestion-prefix audit passed.
[Corrected grants](/private/tmp/memorii-v8-corrected-all-grants-e5c64993.log)
[Installed denial before signing](/private/tmp/memorii-v8-mismatched-grant-denial-e5c64993.log)
[Public machine handoff](/private/tmp/memorii-v8-public-machine-preflight-e5c64993-b.log)
[Exact corrected scenario](/private/tmp/memorii-v8-action-graph-corrected-e5c64993.log)

## Next action

Verify the extra-axis denial on the follow-up installed wheel and complete
the current controlled replicate under the same original judges.
