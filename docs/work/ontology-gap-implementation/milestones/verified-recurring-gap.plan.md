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

Baseline Python 3.12.16 passed 65 learner, observation, observer, and
recurrence tests from a clean archive of `c340addd`. The native sync-only
path needs an atomic initial observation alongside its retained user
source. Keep that mutable projection separate from the composite
admission tuple's exact-replay comparison. That avoids stranding a
retained user source on restart and preserves already-admitted turns
across retries and catalog rotation.

The first frozen product diff passed 69 focused core and catalog tests,
full Pyright, 35 architecture tests and 19 package-preparation tests.
Targeted correctness review confirmed two Level 2 P2 findings. Both have
`changes_required` disposition. A normal delegated response could state
a relation absent from its original because the trusted forwarding
receipt and original shared a lineage token. The runtime follows the
receipt for deduplication but cannot treat the forwarded text as an
independent user assertion. Also, two ordinary exact retries can reach an
already-claimed observation after durable source retention. The second
attempt must join the recorded head without reexecuting the observer or
failing the delivery. The same writer owns both bounded corrections.

The first full installed attempt reached durable generic observation, then
stock Hermes startup failed while draining an unrelated retryable semantic
operation in the shared no-key store. This is an installed-path failure,
even though the observer state is durable. Keep ordinary semantic recovery
and authority checks separate from observation availability. The writer
is tracing the concrete pending cause before changing startup behavior.

The installed ordinary proposal transport is unconfigured without its
credential. The no-key runtime now defers only fresh ordinary extraction.
It still reconciles retained terminal results and local work, and verifies
the registered activated writer, retired inventory and terminal history.
Only valid active ordinary extraction may remain pending in this verify
path. Initial cutover and configured recovery keep strict drain behavior.
The independently reviewed product freeze is
`6a305cc98bc87cb3171c01f5999310b59ee05b62b1796c82e26b8fafe0dbc543`.
A test-only follow-up supplies the native completion's required retained
timestamp and verifies exact sync-only redelivery. The design clarification
digest is `b371dd0f267019be9ca6ad222b754ccff73a726b501dc7eb372bf8ca6ebc7961`.

The shared-store production composition witness passed in 11.96 seconds
without a key. It opened through both adapters, recovered one unavailable
attempt from its pending successor, suppressed generic redelivery and
native forwards, and exercised exact sync-only redelivery. The third
independent user source qualified the gap. Withdrawing that source reduced
the owner-visible count to two and removed eligibility on both bindings.
No job-shadowing candidate, selected version, replay or fact was written.
All 72 focused core and inspection tests and full configured Pyright
passed on the final runtime. The independent reviewer verified the no-key
recovery delta and confirmed no further Level 2 correctness finding.
Hosted PR checks, the installed wheel proof and compatibility probes are
still in progress.

The follow-up provenance review found the same delegation boundary when a
native callback carries a parent link but has no verified forwarding
receipt. Treat those captured and sync-only callbacks as ineligible for
coverage while retaining their source. The regression supplies plausible
novel statements through both routes and verifies zero added evidence.
The updated design digest is
`579f9d0b42cde2124732c087da70d7af24ccc783f1c479687f264ce6a045fb03`.
Native sync-only also consumes a trusted forwarding receipt when no
explicit parent hint is present. It checks the exact session and content.
Redelivery reuses the original sealed lineage under current ingress and
source authority, so consuming the callback receipt cannot make the
immutable source mismatch or qualify it as independent evidence. Targeted
review confirmed the complete native forwarding entrypoint family for
the stated callback shapes.

The product and test candidate is
`ba4a2f295254c5e23ce8cef96d5eddf6db07039d`.
All 126 focused, architecture and package-preparation tests passed from a
clean archive with warnings treated as errors. Ruff, configured Pyright
and identity hygiene passed, and all 1,968 candidate source and test
hashes match. The shared-store witness passed from its installed wheel
under the cached native Hermes image, with network disabled and no API key.
The wheel SHA-256 is
`969805f6b5db098a80eedbe789726a60b20cd09ab74510c7c9dafbc25efd2f29`.
[PR Gates run 46169336187](https://github.com/nrag/Memorii/actions/runs/46169336187)
owns hosted verification for this candidate.

The exact offline wheel also passed the signed-in household bill retrieval
check. The work and household pair completed in 417.00 seconds. The
immutable pre-provenance compatibility snapshot passed no-key explicit
legacy rebase, protected learned recall, and the existing exact evaluation
retry with both installed bindings (2 tests in 803.28 seconds). The
final forwarding delta has its own passing installed regressions.

The earlier hosted [Unit Test Shard 5](https://github.com/nrag/Memorii/actions/runs/46168868963/job/141052486647)
found two issues. The new coverage hook read coordinates from the writer
retry's publication result. The validated observation already owns the
exact retained source ID and digest, so use that coordinate after the
write. The paired-evaluator status fixture also asserted the old response
shape. The expected empty discovery projection now preserves all the
original no-mutation assertions. The targeted clock test, scoped Ruff
and whitespace checks passed. On the frozen repair, the no-key
paired-evaluator test passed in 110.14 seconds and the shared-store
discovery/restart test passed in 11.24 seconds. Independent delta review
confirmed that the original retained identity and evaluation invariants
hold. The repaired head `6508e45c966c7b5ea5b953ec698160f896b4bcfd`
is pushed. [PR Gates run 46170690195](https://github.com/nrag/Memorii/actions/runs/46170690195)
owns hosted verification for that revision.

The earlier hosted unit shards also found two retained-source coverage
compatibility cases. Competing first deliveries can each have a valid,
different exact version pin. Preserve both observations after the winning
source is verified. An exact retained delivery with no prior observation
can attach its first coverage record once catalog authority returns,
without running extraction again. Explicit authenticated redelivery
after catalog rotation can create a distinct current-version observation.
Each existing observation keeps its original pin and bytes through
retry or recovery. The legacy Hermes composite fixture now needs to
assert both retained messages and exactly one observation for the
admitted user child.

All four targeted regressions passed in 10.89 seconds on the final
compatibility delta. This includes explicit redelivery with actual
packaged catalog rotation, concurrent competing first pins, the
composite user's exact retained digest, and the writer clock race.
Independent delta review confirmed no further Level 2 finding.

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
