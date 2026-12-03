# Governed directory checkpoint design

- Work ID: governed-directory-checkpoint-design
- Work type: design
- Delivery fidelity: Level 3 for one installed release-qualification checkpoint
- Status: active
- Coordinator: Codex
- Created: 2026-12-01
- Last updated: 2026-12-01
- Parent WorkPlan: [governed live certification](governed-live-certification-design.plan.md)
- Related WorkPlans: [checkpoint implementation](governed-directory-admission.plan.md), [outcome lookup](governed-terminal-lookup.plan.md), [checkpoint reads](governed-checkpoint-reads.plan.md)
- Canonical inputs: [semantic ingestion architecture](../../design/semantic_ingestion_architecture.md), [temporal retrieval](../../design/semantic_temporal_retrieval.md), [certification procedure](../../development/benchmark_certification.md), [checkpoint cohort](../../reviews/governed-directory-admission/2026-12-01-checkpoint-plan-cohort.md)
- Expected outputs: one reviewed bounded design and an implementation plan pinned to it

## Problem and completion contract

The installed live CLI reaches a retired runtime interface with no provider
factory and stops before transport. The first replacement slice must process
real governed memory writes and reads for one original directory checkpoint
using controlled SDK responses. The benchmark runner supplies the fixture, the
host tool runtime attests the completed invocation, Memorii verifies it and
applies its source policy, the V3 writer owns publication, and the evaluator
scores the resulting scoped answer. The flow runs unattended.

Complete this design when the host authority and egress decision is recorded,
the binding and artifact ledgers name the exact owners and versions, the
feasibility checks for the selected route pass, and a frozen independent
cohort reconciles every implementation-blocking finding. Until then the
linked implementation plan remains proposed. This slice prepares the first
checkpoint. The parent owns the other nine families, live aggregation, the
exact Linux and hosted gates, the 40-by-2 live run, and release signing.

## Sources, scope, and baseline

Apply the precedence in `AGENTS.md`, starting with the core, storage, and
event specifications. The semantic ingestion architecture owns stable
delivery, trust-domain, egress, and graph contracts. The certification
procedure owns the scoring policy and evidence classification. The linked
implementation plan owns execution sequencing after design approval.

The pushed baseline is `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`; the
preflight observes the existing uncommitted source delta, including the
versioned fixture and wheel-proven JSONL lookup and clock changes. Baseline
SHA-256 values are:

| Input | SHA-256 |
| --- | --- |
| Parent design draft | `a8f0476154c5aa02a442b24adfe66246e2135d023b46e674145f4ec0c268b53a` |
| Revised checkpoint implementation plan at preflight | `6a2e4d20a77d50047a2436b0b85733fa60c6ea3020145469bec1a83e517f062a` |
| Prior immutable review | `b4c9abf01c7b1a44c3137c5ad9f4fde25b35b8c373941c7f95048034f3ecb9f8` |
| Tracked product diff | `cd311056dffd5be69f202c00797d0d857b76ab3bc77846dc56121c4708a61ac5` |
| Directory fixture module | `3a3e5e389022d216a0a3d5fd3eb9ee0635637a3ea1c3c4b53fc19cf055e1c71b` |

Preserve the stock profile, public `ProviderEvent` operation vocabulary,
original simulator outputs, and policy digest. The cohort's seed 19, world
index 13 is the first test coordinate. Its expected answer, observation IDs,
and judge labels are evaluator inputs. The runtime receives independently
authored host proofs and visible observations only. A valid fixture signature
does not attest an ownership claim.

## Requirement ledger

The identifiers below are review metadata.

| Requirement | Governing source | Acceptance |
| --- | --- | --- |
| GDA-01 Installed entry and current authority | SIA-R09, R13, R19; release scope; cohort DREV-001 | An installed keyless command selects a verified host and provider policy before work. Unknown, missing or retired authority yields zero dispatch and writes. |
| GDA-02 Exact first write and replay | SIA-R01, R20, R22, R23; DREV-002 | Each source binds exact bytes and current required scope. One enrolled directory invocation has one immutable admission. Conflicting or unauthorized input produces no durable change or dispatch. |
| GDA-03 Scoped project and claim slot | SIA-R18; parent canonical project identity; DREV-002 | Two eligible deliveries join one scoped entity and ownership slot. Separate project/service keys and scopes stay separate. Concurrent independent first uses converge on one alias. |
| GDA-04 Evidence-only report and release | SIA-R06, R18, R22; temporal retrieval; DREV-003/004 | Owen and his exact citation are selected at the checkpoint. The original Iris report is released only as unverified, unknown-speaker evidence. Revocation denies both result channels. |
| GDA-05 Diagnostic isolation and attempt reconciliation | Certification procedure; DREV-004/005 | Historical and rank controls distinguish arrival order. Two observed SDK attempts join one terminal, then exact replay adds zero of each. Controlled output cannot enter certification aggregation. |

## Installed trigger and authority decision

Reserve `python -m memorii.tools.live_certification_policy prove-directory-checkpoint --storage-root <fresh-scratch-root> --authority-root <read-only-authority-root>`
as the bounded trigger. The installed command selects the policy-owned world
internally and invokes the same governed admission and read services the live
runner will later call. `live_certification_policy.main` constructs
`build_directory_checkpoint_runtime` in the benchmark package. It supplies
`OpenAIResponsesApiClient(sdk_factory=controlled_sdk_factory)` as the
`client` implementing `complete` for the existing V3 transport. Add the
factory only at SDK construction inside the real `complete` implementation.
The diagnostic credential resolver returns a fixed nonsecret sentinel
accepted only by the controlled SDK. It reads no provider credentials and
has no network fallback. Its `responses.create` verifies the actual request
against visible inputs and records each dispatch before returning a scripted
response or raising a controlled SDK error. Keep stock request serialization,
retry ownership, and default provider construction. Observe response
parsing and validation at the existing adapter so failed calls, accepted
empty output and rejected responses are distinguishable. Missing or
mismatched transport fails before writer startup and SDK construction.
Run the installed module from outside the checkout with network disabled.
Diagnostic output stays outside live `benchmark_runs`.
The existing `run-replicate` remains fail-closed until the parent wires it.

The wheel has no installed generic `memorii.semantic_ingestion.host_capability`.
The ordinary generic root requires production-domain verified material and
release evidence. The native local source enrollment is user-turn only with
model transport disabled. The Hermes trial's `local_level2` authorization
is home-bound to the stock direct-user profile and expressly supplies
operational learning evidence. The private `scenario_test` construction is
reserved for the separate scenario harness. These are distinct authorities.

**Selected authority.** The configured directory is the authoritative
upstream source for its scoped project ownership results. The authenticated
host tool runtime attests what it actually executed and received. It binds the
enrolled connector identity, invocation, delivery, exact result bytes, scope,
project reference and source time before forwarding the result to Memorii.
Memorii verifies current enrollment and scope and applies the registered
ownership policy. A model response, unregistered shell result, or pasted
directory label fails the enrolled-source check. The built-in shell was used
to test delivery of a tool message in the container smoke.

**Unattended execution.** The test launcher provisions a one-run Ed25519
test authority outside the installed wheel and supplies a read-only
launcher-owned authority root. The verifier-held trust anchor comes from
its own protected input, separate from the signed lifecycle and release
envelopes. The envelopes cannot supply their own verification keys.
The launcher holds all private issuer keys.
The installed command uses the canonical `verify_release_gate` and signed
deployment authorization verifier contracts. Bind a closed
`HostBootstrapMaterialVerifier` adapter to verified release, profile pins,
purpose, wheel, fixture, canonical scratch store, validity and writer target.
The first feasibility experiment must realize this adapter from current
verified artifacts. The wheel ships no test trust anchor or key. The path
selects provisioned inputs, and the composition itself fixes `scenario_test`.
It provisions fixture source enrollment under the verified capability.
This requires no human approval or model credential.

Before opening the store or invoking `BuiltInLocalHostSemanticIngestionCapability`,
verify bootstrap, release, lifecycle and specific deployment authorization
for activation, including the registry history and observation-ledger
target. Missing, expired or mismatched material fails before writer genesis
and SDK construction. Then create an isolated fresh persistent store and
use the private `ProviderMemoryService._from_scenario_test_host` and
`HostSemanticWriterActivation` handoff to the predecessor writer. Invoke
`ProviderMemoryService.activate_observation_ledger` for the separate checked
cutover before intake. On reopen verify the retained ledger and current
authorization. Recheck deployment authority at each subsequent write use
point. Production/default roots, the ordinary scenario runner and the
Hermes trial reject this purpose's material. Generic host discovery has no
diagnostic entry point.

The live matrix uses the existing `verified_semantic` production
trust path with a machine credential issued and scoped by that trust chain
ahead of execution. The live runner verifies current host, source and egress
material for the exact candidate and fixture scope before dispatch. Fixture
keys have diagnostic scope. The model credential authorizes provider access,
while the verified egress policy controls which source text may be sent.
Record actual verified execution mode and preserve the approved policy
dimensions and thresholds. This selects the existing release evidence rule.
The concrete machine credential provision and directory-capable installed
binding remain engineering dependencies of the live run. Release signing
follows qualification.

**Capture callsite.** The keyless factory registers a fixture directory
connector that receives an opaque scoped project coordinate and returns the
original observation as exact UTF-8 bytes. At the successful return, before
rendering or model use, the authenticated host compares the actual return
with the original observation and verifies
`DirectoryFixtureInvocationReceipt.verify(enrollment_key, expected,
observation, observation_index)`. The host then issues a distinct completion
proof from its current enrollment and calls the proposed host-only
`ProviderMemoryService.submit_tool_result`. Fixture receipts stay at the
benchmark boundary. The eventual live host uses the same service by
submitting a completion attested by verified machine authority. Stock host
integrations stay outside this checkpoint. Their tool transcript or
user-turn capture has no proof of the enrolled connector's original return.
The authority accepts completions automatically.

Eligible exact directory ownership has higher rank than eligible direct
participant ownership.
The anonymous report has no ownership rank or egress and is retained under
its independent evidence path. The installed policy owner supplies one
fingerprinted policy to both pipeline admission and dynamic V3 normalization,
then the graph compiler reloads that exact retained policy. Rank derives from
current verified authority and provenance. Fixture scores stay on the
evaluation side. Freeze the egress envelope for each eligible route, including
model, provider, region, retention, training, limits and route. Use
`ProviderEgressBinding` and `verify_current_egress` against a current verified
policy at actual SDK dispatch. The source governance digest alone supplies no
current decision. Recheck the required authority before accepting a response
for graph publication.

The V3 directory ownership policy has coordinate
`("memorii.directory_ownership", 1)`. It pins the report grammar and sealed
decoder separately from the Step-1 bootstrap outcome schema and extends the
existing ownership predicate and value-kind contracts. Its classifier
selects only enrolled directory completions for the
tool route. The connector protocol accepts the whole result
`org_directory result: <subject> owner = <person>.`. Bind the subject to
its authenticated role and span. Ground the predicate and owner spans in
the original result before accepting a V3 proposal. The direct assertion
uses independently authenticated participant authority and the same exact
subject-binding test. Reuse the governed analyzer, prompt, schema and typed
normalizer where their certified grammar applies. Add the enrolled directory
grammar and applicable direct assertion grammar to the profile and pin their
acceptance vectors before activation. A pasted directory line confers no
route authority. Report intake always denies egress. It remains source-only
when the typed classifier cannot establish the proposition.

## Common admission, identity, and result design

**Source boundary.** Admission accepts a versioned host proof for an exact
directory invocation or an exact host-observed source. Both bind current
enrollment or observed-source authority, verified delivery identity, source
timestamp, exact content digest, retained-message identity, complete required
scopes and an external subject with its role and exact span. Invocation
proof additionally binds the enrolled directory, tenant and stable
invocation reference. Decode only the selected typed variant and reject
missing, extra, ambiguous or inconsistent coordinates, repeated declarations,
unsupported versions, scope substitution and mismatched spans. Reuse the
existing canonical typed encoding and source-span units. The fixture verifier
is a custody input to the host, and admission derives the production source
and operation identities. Current ingress is revalidated at use.

Use closed internal `DirectoryToolCompletionV1` and
`HostObservedSourceV1` variants with `AuthenticatedHostIngress`. Share
the existing post-verification admission stage of
`ProviderIngestionCoordinator`. Verify the complete proof before invoking
`_preflight_ingress`, which can initialize writer state. The host verifier
derives required source scopes and fact visibility from installed authority,
compares the signed commitments and rechecks authority at CAS. Thread the
private discriminant and verified metadata through
`derive_source_governance_material`. Keep all public-operation fingerprints.

**Atomic invocation.** Select one private `DirectoryInvocationBindingV1`
index member per directory tool admission and zero for other sources.
Its key uses the stable directory enrollment identity, tenant and invocation.
Principal, delivery and scope are verified values in that member, alongside
the source ID, content, receipt commitment, subject and source time. The
canonical admission CAS persists it with the raw source, admission index,
profile evidence and retention seal. Extend the writer's closed admission
group validator for this selected variant. The existing group permits five
ordinary members and the optional retention seal. Validate the new member
in that same batch, with exact owner, kind, joins, and cardinality. The key
covers legitimate replay and conflicting reuse under another delivery.
Forward the current-authority callback through
`ProviderIngestionCoordinator._admit_with_writer_retry` to
`publish_admitted_source`. For a fresh write, run it inside the existing
linearization and bind a report's exact existing alias, target and lineage
with `RecordDigestPrecondition` checks in the same CAS. For existing record,
reopen, concurrent CAS loser and lost acknowledgement paths, validate the
same current authority and exact retained closure under a protected
snapshot before any success return or downstream work. Existing and
concurrent-winner returns currently bypass the fresh-write callback. Reuse
the exact winner. A denied, mismatched or incomplete closure returns a
content-free failure. Preserve original retained bytes across writer rollover.

**Claim identity and publication.** Bind an opaque external project key
under directory, tenant and stable fact visibility. Scope the checkpoint
host's stable delivery principal to that one fact scope, while independently
authenticating each source's original producer and authority class. V3 uses
the stable delivery principal digest in the ownership slot today. The
directory and observed earlier user source therefore use the same principal
for delivery with independently verified source authority. The diagnostic
factory issues exactly one principal per stable fact partition, binds that
partition on each ingestion and read grant, and rejects a mismatch. Live
machine provisioning must enforce the same issuance invariant.

An eligible first assertion publishes the alias and logical entity with
V3 compare-and-set on the canonical alias key. Derive the first alias revision
coordinate in a separate digest domain from the complete scoped external key,
so independent first uses reserve the same absence. Thread the reservation
through the group plan, validation, commit request and graph CAS. The built-in
group currently carries no required reservation digests. Reuse joins the
current alias revision, target and lineage into the effective read set. A
stale competing writer re-reads under the existing related-conflict owner
and reuses the winner under current authority. Ambiguity and conflicting
keys fail closed. Matching names never join project and service keys.
Introduce `ScopedExternalAliasReservationV1` as a typed sibling in the
existing V3 reservation use set. The winner key encodes connector namespace,
tenant, fact visibility, subject kind and opaque subject ID. First publication
requires exactly one reservation and exact `RecordAbsentPrecondition` for
that key. CAS writes the winner, alias, logical entity and graph group
together. Reuse seals the winner, alias revision, entity and lineage and
writes no new reservation. The activated ledger delegates to the existing
graph-group grammar. Both validation layers must join the new member's
request, assignment and event. Old reservations keep their codec and behavior.

**Anonymous report.** Use the source-only path authorized by SIA's source
admission and bootstrap retention contracts. The admission classifier derives
`RetainedOwnershipReportV1` before pipeline selection. Its initial English
grammar consumes the complete retained source with literal delimiters
`In standup, someone said `, ` owns the `, and
`, but the report was not verified.`. The reported owner is one to four
space-separated Unicode letter tokens with optional internal apostrophes or
hyphens. The project must equal the exact authenticated ownership-subject
span, including casing. Require one parse with half-open Unicode scalar
spans for speaker cue, reported owner, predicate, project, proposition and
verification cue. The proposition contains the owner, predicate and project
spans. The owner quote carries no speaker or entity-creation authority.
Unsupported or ambiguous phrasing supplies no typed report context. Pin the
grammar version in the profile. Its inputs are visible bytes and the scoped
host subject. Keep names, seed, judge labels and oracle IDs outside the rule.

Record `ProfileInputOutcome(kind="unsupported_input",
reason="unsupported_grammar")` because a reported standup attribution falls
outside the selected promotable ownership-assertion grammar. Keep that
closed outcome vocabulary. Add the separately typed
`RetainedOwnershipReportV1` to the protected raw Step-1 record's
`source_admission` envelope as one CTV value. It binds
`("memorii.directory_ownership", 1)`, its exact policy and grammar
digests, original text via the retained source, literal spans, observed
time, unknown speaker, unverified status, and authenticated alias,
target and lineage. Require the seal on the entire raw record. The existing
atomic admission closure stays at five members plus one mandatory seal.
Require a known pin and exact decoder in the protected report reader. A
legacy or ordinary source with no typed member supplies no report.
Invalid, unknown-version or mismatched material cannot release report
content. Verify the exact admission closure and current authority on replay.
At release verify that current lineage still binds the same logical entity.

Typed report evidence is permanently ineligible to start a semantic
operation. Check negative eligibility before any catalog or grant write in
`ProviderMemoryService.submit_structured_fact`, in
`GovernedSourceAdmissionService.allocate_retained_source_operation`, and in
the store's `_validate_retained_source_operation` for captured, uncaptured
and recovery paths. The report opens no preplanning, recovery admission,
lease, SDK call, V3 terminal or graph effect. Keep ordinary structured
inputs, SDK abstention and provider unavailability on their paths. This
addresses DREV-006 at the governed retained-evidence boundary.

**Protected result.** Add an opt-in `RankedOwnershipEvidenceRequestV1`
variant to `ProviderMemoryService.retrieve_context` for the authenticated
host. Require the opaque subject coordinate and semantic reference time.
Bind it to the existing protected principal, agent, purpose, task and
scope grant. The request type fixes the ownership predicate. Resolve one
verified committed V3 owner claim and its exact retained citation. Join
zero or more separately authorized source-only reports for the same subject
and predicate. Use the pinned owner-value normalization to identify a
different reported value. A report with the selected owner value supplies
no contradiction. This compares reported values without creating a person
identity. Each report needs its exact source/index/fence/scope/seal closure
and typed disposition. Each citation carries the source ID, content digest,
observed time, authorized quote, and half-open Unicode scalar coordinates.
The first checkpoint requires the whole original directory result as the
citation quote. A report also carries its alleged-owner and proposition
spans, unknown speaker and unverified disposition. Keep raw records internal.
Return typed content-free denied, unavailable or empty results as applicable.
Preserve legacy lookup and scoped results.

Rank on one detached verified snapshot. Force the existing linearized
release branch. Inside its callback, recheck current host grant and complete
required source scopes for both channels, source/citation digest, V3
terminal and selected owner lineage, and the report's sealed admission and
alias lineage. Refresh active suppression for the exact sources inside the
same callback. The stock catalog projection callback does not cover these
closures. Exclude ineligible evidence before selection. A change affecting
selected evidence during the read denies both channels. Semantic time
selects the claim interval and includes reports at and after source time.
The real protected clock governs authorization and suppression. Missing
protected authority or verification fails closed.

## Production entrypoint bindings

| Requirement | Trigger, owner and authority | Durable effect or failure | Status |
| --- | --- | --- | --- |
| GDA-01 | Installed `live_certification_policy.main` → `build_directory_checkpoint_runtime` → fixture connector completion → `ProviderMemoryService.submit_tool_result`. Pass exact bytes, current `AuthenticatedHostIngress`, and typed proof. | Scenario capability limits activation to its own diagnostic store. Refuse missing composition before source work. | Current wheel has no directory command, host verifier, tool submission or installed startup proof for this profile. |
| GDA-02 | Verified proof → shared intake stage at `ProviderIngestionCoordinator._ingest_semantic_source` → `GovernedSourceAdmissionService.prepare_atomic` → `SemanticIngestionAtomicStore.publish_admitted_source` | Require five ordinary members, one retention seal and one invocation member for a directory result. Report uses the five and one seal. Replay reloads the full closure. | Existing atomic writer and seal component checked. New typed cases are proposed. |
| GDA-03 | `BootstrapCanonicalIdentityBindingAllocationProjectorV3` and built-in group commit. Supply the verified subject binding, stable delivery principal, and sealed alias winner or absence. | Alias and entity publish together. A stale loser reuses the authorized winner. | Existing owner and retry located. Alias reservation has no current production caller. |
| GDA-04 | `ProviderMemoryService.retrieve_context` protected branch → detached verified snapshot → exact V3 committed closure and typed admission closure → locked release recheck | Return an owner citation and separate unverified report, or a content-free denial. | Existing access owners located. Ranked and typed report branches are proposed. |
| GDA-05 | `BootstrapV3OpenAIProjectAssertionsTransport.__call__` verifies current egress on every dispatch, then invokes the SDK. Diagnostic writer joins observed attempts to source, operation and terminal. | Count SDK calls and unique terminals independently. Diagnostic outputs are ineligible for certification. | Stock retry passed with controlled SDK. Directory egress callback and diagnostic artifact are proposed. |

## Verification and failure families

| Family | Required result |
| --- | --- |
| Admission and egress | An invalid startup leaves the fresh path absent and constructs no SDK. Measure invalid source proof and unauthorized replay relative to an initialized writer and require zero additional durable mutations and SDK calls. An admitted source with denied egress issues zero calls and has zero claim effects. Revocation during an in-flight call prevents graph publication. |
| Replay and concurrency | Exact authorized replay, lost acknowledgement and reopen yield the original admission and terminal. Force competing delivery keys for one invocation and two distinct invocations at alias absence. Require one source for the invocation, one canonical alias, and no repeat dispatch on conflict replan. Revoke authority before each success return, including on the CAS loser. |
| Time and rank | After all relevant sources are durable, hold the real grant clock fixed. Assert the half-open updates for Priya, Owen and the later report and run the unchanged seed query. Separate later-but-lower eligible case must still select Owen. |
| Provenance and release | Validate exact digests and spans for both channels and same-scope report linkage. In one store compare a sealed report, a valid empty SDK response, an unavailable proposal and same-literal source lacking typed authority. Report has one sealed admission and zero dispatch, preplanning, recovery, lease, terminal and graph effects. Only the sealed report supplies contradiction. Force suppression between selection and release and require content-free denial. Oracle-only permutations preserve runtime inputs and results. |
| Closed variants | Cross valid variants with wrong issuer, purpose, tenant, namespace, subject kind, predicate, expired or rotated scope, and missing or swapped member. Reject duplicate, extra and unknown-version fields, mismatched hashes, whitespace and Unicode span shifts, overlapping unrelated spans, nesting, appended text and wrong role. Check identical text on untrusted public ingress, absent alias, wrong alias lineage, and alternate writer or replay paths. Verify report-backed captured, uncaptured and recovery paths cannot start an operation or change state. Preserve eligible structured sources. |
| Transport and artifact | Record at the SDK call. Expect two dispatches for retriable failure then success, one verified terminal, then zero/zero on replay. Exercise a second operation with a different attempt count to prove source/fence/attempt ordinal and terminal joins independently of total counts. Keep provider success, valid empty, rejected validation, and unknown/denied terminal separate. Bind diagnostic output to wheel/policy/fixture digests and prevent it from entering live aggregation. |
| Compatibility | Preserve historic public event and reservation bytes, decode old source/terminal material, and verify profile and projection pin policy before enabling on existing data. Rollback disables the new route and preserves evidence and replay. Fresh scratch proof makes no production rollout claim. |

Run focused source checks on the local toolchain and the installed-wheel
proof under Linux/Python 3.11 with warnings as errors. The future installed
checkpoint belongs in Package Smoke. Persistence, reopen, CAS and compatibility
belong with the existing Durable Storage Integration owner. Benchmark
Contract Tests own the corpus, artifact and policy identity assertions,
feeding Benchmark Contracts. The parent owns the hosted live gate. Use the
existing field-aware identity-hygiene gate with one mutation for each new
command, schema discriminator, persisted record, and diagnostic surface.
Require the fixed legitimate positive corpus and no broad exception.

## Identity and change-impact ledgers

| Surface | Identity class and current owner | Dependent artifacts and gates |
| --- | --- | --- |
| Installed `prove-directory-checkpoint` | Behavioral CLI name; existing policy module. No planning coordinate in command or output IDs. | Wheel package, Package Smoke, diagnostic manifest. |
| Host proof, invocation record, alias reservation and scoped result variants | `DirectoryToolCompletionV1`, `HostObservedSourceV1`, `DirectoryInvocationBindingV1`, `ScopedExternalAliasReservationV1`, `RetainedOwnershipReportV1` and `RankedOwnershipEvidenceRequestV1` are behavioral protocol identities. Design and review numbers are metadata only. | Typed registries and readers, profiles, pinned vectors, replay/rollback assertions, Durable Storage Integration. |
| Scoped rank/egress binding | Verified policy revision and model binding are distinct protocol identities. | Manifest, component/prompt/model CAS pins, activation record, current policy verifier, wheel input inventory, source revision and benchmark reports. |
| Original and directory-supplemented fixture | Existing `governed-directory-v2` fixture version. Original corpus and evaluator inputs retain their separate identities. | Content digest, fixture manifest, oracle-isolation and benchmark contract tests, eventual live summary outside this slice. |
| Controlled transport trace | Behavioral diagnostic schema; SDK attempt ordinal and operation/result identity belong to the evidence record. | Typed diagnostic manifest and source join, with zero live certification eligibility. |

Product and generated artifacts remain at their preflight baselines. The
implementation must produce profile, catalog, grammar and egress manifests,
bind component, prompt, model and grammar hashes, and verify those exact
payloads at release and activation. Persisted variants require exact typed
registries, codec vectors and writer/reader conformance. Existing profile
pins stay in force for stock roots. The diagnostic manifest carries wheel,
profile, policy, registry and fixture hashes, authority domain and actual
attempt/terminal joins. Package Smoke consumes the installed command result.
Durable Storage Integration owns CAS, replay and rollback. Benchmark Contract
Tests own fixture equivalence and reject diagnostics from live aggregation.

## Feasibility evidence and progress

- 2026-12-01. Regenerated the selected original input in the prior review and
  reproduced the keyless `run-replicate` composition error with zero SDK
  initializations. The absolute runtime block is selector absence.
- 2026-12-01. Inspected the previously built exact working-delta wheel.
  Import and package entry-point inspection succeeded from the unpacked wheel.
  It contains the Hermes and acceptance roots and no generic host capability.
  The installed stock egress rule denied the exact seed directory text when
  classified as a tool source. Substituting the direct-user classification
  for the same text passed that filter, demonstrating why the stock profile
  cannot be reused for the directory as-is.
- 2026-12-01. Ran 12 existing authority, scoped admission, exact-replay and
  writer handoff checks with warnings as errors. They passed in 2.24 seconds.
  Five focused signed egress, temporal boundary, projection and rollback
  checks also passed in 1.64 seconds. These are prerequisite components.
- 2026-12-01. The verification mapper substituted the SDK boundary on stock
  local ingress. A provider failure followed by a successful response
  produced two observed dispatches, one committed V3 terminal, and zero new
  dispatches/terminals on redelivery. This was workspace execution via the
  installed entry-point metadata with network denied. It proves feasibility
  of the retry discriminator on stock inputs, while the directory proof is open.
  [Exact probe](/private/tmp/memorii-governed-retry-probe.niZc7a/probe.py)
  [Recorded result](/private/tmp/memorii-governed-retry-probe.niZc7a/result.txt)
- 2026-12-01. The coordinator reran the exact probe outside the repository
  with `PYTHONPATH` pointing only to the unpacked, previously built package
  from the reviewed working delta. Result was the same. The probe's printed
  scope field is a hard-coded workspace label. The command and prior import
  origin check establish the wheel execution context for the rerun.
- 2026-12-01. Black-box runs on cached Hermes, Pi and OpenClaw images returned
  the original Owen fixture text as a tool message. Pi and OpenClaw's installed
  Memorii integrations acknowledged the user-prompt requests and omitted the
  tool result. The Hermes run observed only its host tool reply. This checks
  tool-message delivery, while the authorized source boundary remains open.
  [Hermes log](/private/tmp/memorii-host-tool-smoke-_2ees_a6/hermes.log)
  [Pi log](/private/tmp/memorii-host-tool-smoke-_2ees_a6/pi.log)
  [OpenClaw log](/private/tmp/memorii-host-tool-smoke-_2ees_a6/openclaw.log)
- 2026-12-01. The follow-up cached Hermes container captured the tool result
  in the host provider transcript. Its stock Memorii diagnostic stream
  captured the user prompt but omitted the tool result. This establishes
  the observed capture limit at that pin. The installed completed-turn
  implementation validates tool transcript pairs and emits governed sources
  only for user and assistant messages. No host internals were changed.
  [Hermes follow-up log](/private/tmp/memorii-hermes-tool-capture-kkqof47_/hermes-capture.log)
- 2026-12-01. The report preflight ran 12 existing source admission and
  retention seal checks and a stock installed-Hermes abstention regression
  under warnings as errors. The retained-report design derives from these
  owners and the source-only contract. Its new path has yet to run.
- 2026-12-01. A read-only text preflight regenerated the unchanged policy
  settings across all 40 seeds. In all 120 source-trust worlds, the directory
  and report patterns selected the exact fixture-bound subject spans.
  Appended report text and a case-substituted subject binding were rejected
  in each case. Seed 19 world 13 matched the original Owen and Iris text.
  This proves corpus fit for the declared patterns. It does not exercise
  the installed report parser, authority or writer.
- 2026-12-01. Selected host attestation plus Memorii policy for source
  authority. Selected automatic fixture enrollment for the keyless proof and
  the existing verified production trust path for the unattended live matrix.
  This supersedes the earlier proposed choice of certification trust domains.
- Delegation. Three independent read-only preflight mappers covered installed
  authority, canonical storage and scoped read, and verification. The
  coordinator selected the common design and owns this WorkPlan.

## Review and limits

The prior checkpoint cohort findings are reconciled into the requirement and
verification ledgers. A targeted spec, correctness and test review of draft
SHA-256 `3aab44bc3bf6b0f81d83a9e5c9c58c49b416f3042ee309eff91896ff07be9f7c`
recorded an open authority choice and the need to prove the local report
terminal route. The review remains the record of its frozen baseline. The
current design selects the existing release rule, a proposed private
tool intake and source-only report retention.
[Authority and feasibility review](../../reviews/governed-directory-admission/2026-12-01-authority-and-feasibility.md)

The targeted independent delta on the archived draft confirmed five findings.
The design now specifies the corresponding corrections.
[Installed checkpoint readiness review](../../reviews/governed-directory-admission/2026-12-01-installed-checkpoint-readiness.md)

| Finding | Design correction | Proof still owed |
| --- | --- | --- |
| DREV-007 | Independent launcher trust, pre-genesis verification and explicit ledger cutover. | Installed positive startup, reopen and authority denial. |
| DREV-008 | Private typed evidence under the stock unsupported-grammar outcome, bound to the directory policy and exact source seal. | Protected decoder, same-store controls and retained replay. |
| DREV-009 | Controlled SDK factory inside the real adapter with a private sentinel and separate response validation evidence. | Exact request, attempt join and zero-dispatch denial. |
| DREV-010 | Checked fresh CAS and equivalent check for all replay winners. | Revocation, conflict, lineage and lost acknowledgement. |
| DREV-011 | Negative eligibility at all retained-operation owners and explicit locked recheck of both channels. | Alternate promotion denial and independent release races. |

The four trust-domain/JSONL activation checks, three signed lifecycle checks,
and 42 verification-lane checks passed with warnings as errors. The cached
wheel verified outside the checkout exits 2 at argument parsing for the
proposed command. This shows absence of the installed entrypoint. It does
not exercise a rejected authority at the new entrypoint.

The design is ready for the first bounded feasibility experiment. The
candidate freeze gate remains unmet for installed diagnostic activation,
tool intake and protected ranked/report joins. Full approval requires
evidence connecting those bindings. No release gate ran during this review.

## Next action

Build the minimal installed composition proof. From an off-checkout fresh
wheel, verify the separate test trust, activate and reopen the protected
ledger, and deliver one exact enrolled fixture completion through the
canonical source CAS. Repeat with missing, expired and foreign-purpose
authority and verify no memory writes or SDK construction. Exercise the
controlled SDK handshake through the real request adapter before expanding
to alias publication and the ranked owner and contradiction read.
