# Recover interrupted direct memory comparisons

- Work ID: retention-recovery
- Work type: debugging
- Delivery fidelity: Level 1, private direct pilot
- Parent: memory-contribution.plan.md
- Base: bc2816c13d0e582e589efd4fb616e02b74f8dc76, local extraction-recovery checkout
- Status: completed for local recovery
- Created and updated: 2026-12-15
- Budget: two focused correction cycles plus independent verification. No paid requests, credentials, Hermes, production changes, CI or deployment.

## Incident, expected behavior and environment
The direct OpenRouter pilot should preserve successful results, fail closed on invalid content and retry scoped recoverable errors with accounted usage. On the Mac the first known live run of source-recovery-v1 stopped at 16 attempts. Input /private/tmp/memorii-vineyard-replay/retention-live.ssko8k0x/comparison.json has SHA256 d13b693de54bd4830ebd8d1df077c37283ed9b4580d5ce62e4d730b5165d6a15. There are 15 successes and one unexpected_completion. No score exists. The 198-cell offline comparison previously used valid envelopes or malformed typed output. Only the local direct pilot and the synthetic evaluation adapter's receipt metadata are in scope. Preserve model, prompts, score, new and saved request bytes, strict transport, budget and typed output.

## Governing sources and reproduction contract
AGENTS.md, .agents/PLANS.md, debug-problem, prompt_contracts, memorii_spec, local pilot README, Pilot.call, WorldTrial.resume and call, Gateway/Endpoint and _response, pinned partial, archive replay and protocol tests. Repeat with Python 3.12 and an in-memory opener. Verify the first request digest after resume, then return one complete HTTP envelope with a single failed choice and known usage, followed by a valid completion. Preserve original files. The exact old rejected body is unavailable. No claim about why the upstream service produced it.

## Timeline, hypotheses and experiments
- Suspected schema failure. Unknown typed answers should be recorded as invalid. Actual attempt was failed before parsing, 997 input, 151 output, USD zero. Disproved.
- Suspected cost ceiling, archive drift or model mismatch. The saved total is USD 0.0064506 with a matching model. Replaying on matching scripts consumed all 15 unique responses and dispatched the failed digest first to an in-memory opener. Disproved.
- Suspected insufficient distinction of upstream noncompletions. Reproduced once in one run. A controlled choice with finish_reason error triggered the same generic ValueError on its first attempt. WorldTrial retries StructuredResponseError only, so a known-cost failed choice aborts. No saved diagnostic distinguishes error, empty response, refusal or tool call. Confirmed collector cause. Underlying provider trigger unknown.

## Implementation, owners and evidence
The coordinator owns the plan, pilot retry and resume policy, local verification and deployment to the existing worktree. One worker owns only the disjoint adapter diagnostic delta in staging. Narrow read-only correctness and test checks at freeze. No changes to acceptance or output. A legacy partial must keep exact input, wire, script and cost checks. Roll back by using the prior checkout with the unchanged original partial.
## Correction and regression proof
The adapter keeps its original failed receipt and records an allowlisted reason without upstream text. Only the retention collector automatically retries priced choice errors, absent messages and empty content. Each send still goes through the accounting and validation boundary. Up to three sends per request per invocation, subject to the original global limits. No automated refusal, tool, filter or unpriced retry. Manual restart is separate. No change to content generation, protocol, extraction, model, grading or thresholds.
The previous collector manifest is checked in full. Its only permitted script substitutions are the collector and its offline checks. Reconstructed wire identities must consume every saved success and match the interrupted request before a new send. No checkpoint migration on disk. Prior failed spend counts and the new report preserves the parent digest and original receipts.
- Reproduced pre-fix one failure with no retry. On the installed delta, the exact partial replayed 15 successes. An injected provider choice error triggered a retry on the identical request starting 65dbf239. All 198 cells finished with a local opener. Asserted no new requests for a prior successful digest, preserved all 16 receipts and verified the input file unchanged. No new live quality evidence.
- Confirmed a separate compact-update case raised a divergence error before reaching a prior shortened response. Replaying only the recorded context overflow decision recovered the cached compact request without re-dispatch. The original incident did not have an overflow.
- Frozen checks exercise the end-to-end local envelope, schema and cost guards, malformed responses, terminal reasons, repeated transient errors, script drift and recovery. Report /private/tmp/memorii-vineyard-replay/retention-offline.1vz47oig/replay.json. Elapsed 2.3 seconds.
- Verified bash -n and both --compare-retention and --compare-worlds launchers offline. Ruff checks, pilot formatting and Pyright passed. Python -m pytest -q evals/source_extraction/test_model_comparison.py passed 5 controlled tests. Adapter unchanged across final delta. Vineyard identity selection passed 19 tests and repository identity scan passed. No key, live gateway, or Hermes.
- Delegation under inherited session capacity. completion_diagnostic owned only the receipt classification. Coordinator validated the patch directly. Independent read-only resume_correctness and resume_tests checked frozen bebf25d5, confirming collector cause and regression detection. No P1/P2. The compact regression was confirmed and covered in a bounded delta. Explicit manual resume differs from automatic retries. Suppressed the suggested command for explicit tool calls and refusals. One import-order lint issue from staging resolved in final checkout. No unresolved material issues.
- The original provider-side reason remains unknown. A new report can distinguish refusal, tool invocation, provider choice failure and malformed completion by category. No promise of provider availability.

## Closure
Digest uses shasum -a 256 on decision_pilot/retention_trial.py, decision_pilot/retention_checks.py, belief_worlds/extraction_openrouter.py and decision_pilot/README.md piped to shasum -a 256 in evals/source_extraction. No PR, workflow or release is in scope. CI fields do not apply.
```yaml
base_revision: bc2816c13d0e582e589efd4fb616e02b74f8dc76
reviewed_revision: bebf25d567b7a89ec1cdfeebdc63f0a7c081c32f42659d0349ad3658593bb71e plus bounded coordinator delta
tested_revision: 23ce198cde2450dd7901a4892fe5c5623ad8fab047a14e5c6e27dc0325bcc259
tested_tree_digest: 23ce198cde2450dd7901a4892fe5c5623ad8fab047a14e5c6e27dc0325bcc259
tree_state: local uncommitted extraction-recovery
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: [exact_partial, retention, worlds, model_comparison, identity_tests, identity_scan, ruff, pyright]
passed_local_jobs: [exact_partial, retention, worlds, model_comparison, identity_tests, identity_scan, ruff, pyright]
known_local_failures: []
failure_exclusions: []
workflow_identities: []
ci_event: not_applicable
ci_executed_sha: not_applicable
ci_executed_ref: not_applicable
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: not_applicable
acceptance_gate_inventory: [local_pilot]
github_run_urls: []
pr_head_sha: not_applicable
pr_base_sha: not_applicable
merge_base_sha: not_applicable
required_checks_green: not_applicable
```

## Next action
Operator can resume the pinned report through the direct launcher.

See [reader recovery](reader-recovery.plan.md) for the subsequent malformed JSON correction and multi-gap resume tests.
