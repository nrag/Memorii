# Recover a partial paired attention run

Work type: debugging. Fidelity Level 1. Status complete for local recovery. 2026-12-15.
Base bc2816c13d0e582e589efd4fb616e02b74f8dc76 and frozen local pilot d417e329.
Parent attention-timing.plan.md. Related decision-pilot-recovery.plan.md.
Coordinator owns CLI, replay, proof and records. One isolated worker for the validation
diagnostic only. Budget three focused experiment families and one frozen delta review.

## Incident and timeline

The first observed Mac paired-memory-retrieval-v2 monitor failure stopped the user run
at attempt 41. The signed ending transcript reader returned 185 tokens. Total spend through
failure was 0.025236645 USD. 34 reads and six writes passed, no grades. Source
/private/tmp/memorii-vineyard-replay/memory-live.mmhtg6hx/comparison.json
SHA256 d25d2865bfd8462f5a12ddba8364e7f4ed893f735b49f46f9a3645c1010459b0.
All original script hashes match the parent. Partial output must never count as success.
The older note-overflow continuation cannot resume this task. No production, package,
grading rule, prompt, schema, network, Hermes, or CI changes. Only the operator sends requests.

## Reproduction and competing hypotheses

| Cause | Supporting evidence | Contradicting evidence | Experiment | Result | Status |
| --- | --- | --- | --- | --- | --- |
| Transport or length | Call stopped | Valid provider response, below 1,000 tokens | Inspect receipt | Local invalid_output after completion | disproved |
| Provider output violated local cardinality or type checks | Wire lists size limits in descriptions only | No raw body saved | Rebuild exact wire, try six or zero citations, three alerts and empty message | Same generic failure in all four cases | supported |
| Loss of diagnostic and inability to resume | Only validation_error string persisted | Existing recovery covers other mode | Trace parse, call and run | Parser drops field details and live loop aborts | confirmed root cause |

The provider-specific trigger cannot be reconstructed. The local renderer passes structured
types but portable_schema moves bounds into descriptions. A malformed reply is rejected as
intended. Removing the parser details and lacking a paired replay branch left the operator
with an undiagnosable, expensive restart. Old checks verify rejection alone. Preserve the
wire, strict parser and timing/score identities. Add safe location and bound diagnostics,
bounded identical retries, and hash-pinned reconstruction of successful prefix and spend
before any new call. No modifications to original evidence or guesses about missing replies.
Rollback by omitting recovery. No migrations. Use behavioral names only.

## Progress and roles

One inherited-model worker delivered only validation_diagnostic.py. The coordinator
owns all other files and commands. Added monitor_recovery.py, run.py and memory_trial.py
integration, and a local pinned resume-memory.sh. The first blocked-opener experiment
rebuilt all 40 successes without a send and matched the exact rejected request hash
5f7d9bf5f4c63a017224d15629dffbf99718f05dd5572f676959a0cd222947f4.

## Rehearsal

The local pinned launcher matched all 41 archived requests and only dispatched to a
controlled opener for six reads, two state updates and eleven simulated grader batches.
Grade batch counts depend on actual outputs. No old success repeated. Input digest unchanged.
The focused malformed-payload and replay tests passed. Pyright identified the optional
digest type and the public error-type import. Both are corrected before freeze.

The 7fb74fa0 frozen recovery passed local tests and targeted independent correctness review.
The independent test reviewer identified one Tier 1 verification gap (Not applicable,
changes_required, verification). In-memory substitution of a generic persisted error was
undetected even though the exception itself had useful details. Check both failed receipts
for the error code, field, observed count and permitted count. No product findings.

## Closure

The test-only correction detected the same generic-receipt mutation. Both invalid
attempts retain schema field, type and bounds while unknown fields and values are excluded.
The final targeted recovery, pinned rehearsal, Pyright, Ruff, formatting and identity checks
passed. Unchanged broader behavior passed at the preceding freeze via the shared Python
environment and bash /private/tmp/memorii-decision-pilot.KuMHtw/run.sh with --compare-memory
(5.11 s), --attention (1.40 s) and no options (1.35 s). Shell syntax and 19 identity
tests passed. The adjacent resume-memory.sh without flags reproduced the exact archived
prefix and simulated continuation in 2.55 s. Use --live only by operator choice.
No external calls, persistent state or CI changes. Original hash verified after rehearsal.
Scope covers the two existing launcher modules, three new recovery Python files, pilot
README, personal wrapper and plan only. No other research delta included. Original
provider error subtype remains unknown. Rollback by omitting the new resume mode.

```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: 7fb74fa0715e04956a1f41c89e170457a30ccd796ade24b6fcab2c0958cdc5fa
tested_revision: &tested b01ff62f34d911085788b717a53c87fc35c67bd8a4605b4a3fea3f2660980a63
tested_tree_digest: *tested
tree_state: parent pilot digest procedure plus test-only receipt mutation fix
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: &checks [rehearse, recovery, paired, passive, original, identity, lint, format, pyright, syntax]
passed_local_jobs: *checks
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: &local not_applicable_personal_pilot
ci_executed_sha: *local
ci_executed_ref: *local
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: *local
acceptance_gate_inventory: []
github_run_urls: []
pr_head_sha: *local
pr_base_sha: *local
merge_base_sha: *local
required_checks_green: *local
```

Next action: None for the local fix. Operator controls paid continuation.
