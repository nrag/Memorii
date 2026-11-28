# Verify a recurring transcript coverage gap

- Order: 3. Status: active at Level 2. Baseline: `7c2aed96`; product head pending.
- Requirements: partial OLE-01/02/07/08/11/12/14.
- Dependencies: closed learned review and recovery, [recurring-gap capability and attribution design](../design-recurring-gap.plan.md).

## Execution boundary

Route Hermes retention and generic authenticated source intake through the
existing provider observation path. Extend the `OntologyObserverCapability`
binding and reuse the durable `CoverageObserverRunner` and recurrence CAS
repository. Freeze one host-supplied or local binding, exact version and
egress policy, evidence attribution, status shape and second-relation
witness. The adapter admits authorized sources. Core verifies spans, identity,
lineage, scope, alias coverage and whether the problem is catalog coverage.
Carry forward the existing pending and attempt recovery contract. Binding
changes must preserve earlier observation history; disabling the binding
leaves the packaged workflow usable and eligible observations pending.

## Acceptance and verification

- Two actual adapters feed one scoped group. Three independent lineages
  across two sessions qualify the gap. Repeated delivery, verified copies,
  alias hits, quoted/untrusted text, ambiguous roles, extraction failure,
  protected recall miss and agent exposure failure do not inflate counts.
- Authorized scoped status shows accepted evidence count, exclusion reasons
  and pending/unavailable state without exposing an unrelated source.
  Check duplicate and rejection suppression. Retry and reopen preserve
  evidence counts. No key, remote fallback or speculative committed facts.
- Verify capability authorization and outage/recovery through an installed
  local or host binding. Scripted classifier outputs establish plumbing.
  Record manual capability behavior separately. Candidate creation and
  independent withheld evaluation follow in the next packet.

```sh
python -W error -m pytest -q -p no:cacheprovider \
  tests/unit/core/semantic_ingestion/test_coverage_observation.py \
  tests/unit/core/semantic_ingestion/test_coverage_observer.py \
  tests/unit/core/semantic_ingestion/test_coverage_recurrence.py \
  tests/unit/integrations/test_hermes_memory_provider_bridge.py
```

Close with durable group and binding proof, applicable gates and focused
review of attribution, scope and ordinary failure handling.

## Readiness and ownership

The active PR is #126 on `codex/durable-delivery-implementation`. The
baseline tracked tree is clean. The untracked Virtual Employee and v8
release work belongs to parallel operations. The current milestone uses
the existing schema/registry and the exact retained-source and recurrence
identities. Observation history keeps each binding version. The design
adds an agent-neutral local observer binding and typed status projection.
No migration or registry replacement is required.

The fast read-only mapper traced the native and generic production
bindings. The generic admission and native capture already write an
observation with retained source proof. Native sync without capture admits
the user source but omits the observation. The shared runner can aggregate
a second signature, but the installed callback unconditionally sends every
eligible group to the mentors-only candidate owner. Current installed
status has lifecycle state only. The core source-scoped status method
has no installed caller and no group summary. Same-binding recovery
skips unbound pending observations. The coordinator owns the design,
plan and verification evidence. A single worker owns overlapping
product and test files after the focused pre-code review.

The frozen design digest is
`40e3aea7224e44d85def4d1b481c5ade103cad5560299ac706bbd2c5ce96909d`.
`retry_mapper` traced authorization and native fallback as the fast
read-only mapper and reviewed the boundary. `inspection_tests` reviewed
the validation matrix before code. The design now distinguishes original
content identity from the retained artifact digest and uses authenticated
origin proof for independent identical wording. Its final clarification
separates retry on the original historical pin from first binding of
pending work on the still-selected pin. `retry_writer` owns the
single overlapping implementation slice. The coordinator owns reporting
and versioned artifact pins.

## Validation matrix

| Behavior | Proof and failure signal |
| --- | --- |
| New observer grounds an assertion | Focused parser and runner checks. Exact direct sentence yields its ordered roles and typed signature. Fabricated signature with exact raw quote, invalid roles, negative, question, attribution and quotation cases produce no gap. |
| One owner across adapters | Installed dual-root test against a single durable store. Verify independent counts 1, 2, 3 and distinct sessions, repetition and verified native forwarding. Exercise capture and sync-only fallback, with no second observation when completion joins an existing capture. No shadowing candidate, evaluator, replay, pointer, or fact. |
| Distinct causes | Known catalog predicate or alias fails coverage verification. Unsupported tooling, extraction and recall/exposure misses cannot add gap evidence. Unknown provenance remains uncertain. |
| Outage and absent capability | Inject an ordinary outage after durable admission and reopen with the same binding. Pending survives no consent and only gains a bound successor after enablement. Assert old records retained, no count increase on further reopen and untouched packaged recall. |
| Scope and privacy | Exercise both installed status bindings. Foreign/revoked evidence cannot change counts or appear in status. Withdrawal takes a qualifying group below threshold. No raw source IDs, text, sessions or read-triggered writes. |

The common verification record includes the hosted PR workflow selected
tests, source-manifest validation, full static checks, focused regressions,
and the installed no-key proof. Source and test pins affected by the
candidate are refreshed only after the implementation freeze.
