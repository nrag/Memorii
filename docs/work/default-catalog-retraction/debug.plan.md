# Default catalog retraction

- Work type: debugging
- Delivery fidelity: Level 3
- Status: active, investigation and scoped verification complete
- Coordinator: Codex main thread
- Parent: [Installed native memory continuity](../native-host-memory-continuity/implementation.plan.md)
- Baseline: `543a2dc2e2ff7287cda314fab01ad98d93c559fd` checkout with concurrent unrelated changes
- Budget: three baseline cases, one boundary-isolation probe, one bounded repair, and a focused adjustment if the first regression pass identifies a failed assumption.

## Objective and scope

A user can withdraw an exact current default-catalog proposition with an
explicit, separate source-grounded retraction anchor. Missing, foreign, or
ambiguous targets terminate without graph effects. Preserve ordinary facts,
corrections, legacy same-quote retractions, current and historical reads,
canonical statement digests, and persisted schemas.

This debugging slice owns the Hermes retraction input boundary, the existing V3
canonical target projector, and focused regressions. The parent owns release
artifacts, live-model evaluation and release approval.

## Incident and reproduction contract

Initialize managed SQLite with the default format, authorize local Hermes and
the structured tool, commit the shipped corpus ProductService fixture through
the advertised tool, and complete the turn. Capture the next turn and fetch the
tool schema again to establish its independent retained catalog pin. Submit a
typed retraction against the first turn's claim. Inspect the response, current
and history reads and the provider logs.

The incident was reproduced in a fresh managed v8 macOS installation with no
model transport. It affects explicit outer-plus-inner retraction evidence. The
earliest affected version is unverified. The same-quote legacy control works.

## Timeline and experiments

| Probe | Source and nested target | Observed baseline |
| --- | --- | --- |
| Exact control | Identical source and target to the initial assertion, existing predicate anchor | Committed, current empty, history retracted. |
| Distinct quote | Exact original proposition nested under a new explicit retraction statement | Hermes rejected, current still active. |
| Changed target | New explicit retraction text also used as nested target | Planner raised canonical identity absent and fallback terminal writes hit a lease mismatch. Current still active. |
| Boundary isolation | Distinct quote, temporary scratch Python shim relaxed only the Hermes equality check; submitted nested bytes and all downstream paths remained real | Committed, current empty, history retracted. |

The scratch probes were run from outside the checkout, using
`PYTHONPATH=memorii .venv/bin/python` against the current sources.

## Hypotheses

| Hypothesis | Result | Status |
| --- | --- | --- |
| Canonical entity-valued claims have no usable retraction target | Disproved by the exact same-quote control. | disproved |
| Tool shape forces the outer action quote into an exact historical statement selector | Distinct quote rejected in Hermes, while the scratch adapter-only change committed it. | confirmed root cause |
| Missing canonical identity evidence can be a regular unresolved planner outcome | The changed-target probe threw before the materialization planner could emit its typed terminal. | confirmed root cause |

## Fix and acceptance

Validate the enclosing retained sentence independently from the exact nested
fact. The new distinct-quote path verifies a unique target, a unique disjoint
action anchor, and target-scoped endpoint and temporal quotes. Keep the
canonical selector and all recorded digests unchanged. Consume an explicitly
sealed absent identity as no candidate and let the existing planner produce its
zero-effect terminal. Continue rejecting missing canonical proof or dependency
rows. No migration is expected. Rollback is a code and artifact revision
rollback using the existing schemas.

The regression must prove explicit literal and entity retractions and retain
ordinary facts and corrections, deny malformed evidence, and cover zero,
multiple and wrong-scope canonical matches. Verify old current/historical
behavior and any artifact authority selected by the changed source files.

## Local evidence

- The post-fix managed v8 probe commits the original exact same-quote form and
  the distinct-anchor entity-valued form. Both leave current reads empty and
  retain one retracted historical assertion. The changed-target control now
  abstains with the prior assertion still current and no planner or terminal
  lease exception.
- The managed Hermes retraction suite passed seven tests with warnings treated
  as errors. It covers literal and entity claims, retry of the same operation,
  current and historical reads, and five invalid evidence cases.
- The canonical target and default-catalog suites passed 118 tests with
  warnings treated as errors. Missing, multiple and foreign claim targets
  reach the planner's typed zero-effect outcome.
- The legacy Hermes bridge correction, literal retraction, historical
  as-of reads, and symmetric recall across reopen passed in 586.37 seconds.
- The coordinator ran all seven retraction regressions against the exact
  installed `f402165b` wheel. All passed in 183 seconds.
- Ruff and planner Pyright passed. Explicit Pyright on the Hermes module
  produced the same 14 diagnostics as the comparison baseline. That module
  lies outside the configured Pyright include list.
- Neither changed runtime file is selected by the 6,516-row registered decoder
  source manifest. The enclosing release candidate inventory hashes both
  files. The installed `f402165b` run covers the rebuilt wheel. The release
  coordinator owns the enclosing candidate inventory and required gates.

The bounded implementation evidence covers the Hermes validator, V3 target
projector, two focused regression modules, and the existing legacy bridge
selection. No unresolved defect was observed in this evidence. Level 3
WorkPlan closure still requires the independent specification, correctness,
and test reviews and the revision-bound closure record. The installed run
alone does not satisfy those requirements.

## Next action

Review the complete retraction evidence on the coordinator's frozen candidate.
