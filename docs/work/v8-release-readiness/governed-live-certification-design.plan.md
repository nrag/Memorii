# Governed live certification

- Work ID: governed-live-certification
- Work type: design
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Created: 2026-11-30
- Last updated: 2026-12-01
- Parent WorkPlan: [v8 release acceptance](first-release.plan.md)
- Related WorkPlans: [package qualification](candidate-a351d418-qualification.plan.md)
- Canonical inputs: [certification policy](../../development/benchmark_certification.md), runtime benchmark design, baseline `a351d418`
- Expected outputs: a reviewed governed composition contract and a local production-path probe

## Objective and completion contract

Run the existing live certificate through supported authenticated admission,
governed persistence and scoped reads on the exact installed candidate. First
prove the narrow production boundary without credentials and map every
required benchmark surface. Design approval requires a demonstrated path for
the corpus's trust, scope, extraction, retrieval and telemetry semantics, and
independent review. Live evidence stays outside design completion.

## Constraints and alternatives

Keep all certification policy dimensions, thresholds and terminal failure
accounting. Rank from supported production facts and scope. Keep simulator
oracle data off the provider and runtime paths. Never create a second writer
or infer provider attempts from the existence of persisted facts. Calling the
legacy runtime with the stock provider factory fails at a later missing
service. Calling the fixed project-only adapter cannot handle the matrix's
preference, belief or action families. A typed synthetic host must obtain
authenticated source scopes through the same owner as production, and the
runner must read authorized terminal outcomes and ranked results.

## Production entrypoints and verification

Follow `live_certification_policy run-replicate` to `run_runtime_scenarios`.
Exercise its replacement composition through a keyless installed probe with
one visible assertion and checkpoint. Replace transport at the client seam
only, exercise normal governed commit and authenticated read, prove foreign
scope denial and show oracle permutation leaves runtime inputs unchanged.
Capture requested/actual model, call outcomes, validation failures, fallback,
and every attempt at the typed transport boundary. Require explicit mappings
for trust, task, preference, temporal and execution lanes before claiming a
full replicate. The approved final matrix has 40 seeds and two replicates
per seed and requires the revision-bound `LiveGateSummary`.

## Progress, delegation, and limits

- `live_runtime_mapper` (Spark-class read-only) traced the CLI, source-only
  service, authenticated ingress, V3 commit/terminal reads, retrieval seams,
  and missing typed transport evidence. No provider calls or writes. The
  installed Hermes composition binds official user provenance and only user
  and session scopes. It cannot directly enact the matrix's task and varied
  trust contexts. Governed ranked read parity must be proven independently.
- Installed product test `test_installed_hermes_completed_turn_commits_and_recalls_after_reopen`
  passed with controlled transport, including foreign author, agent and
  installation denial. The isolated one-assertion probe made one controlled
  transport call, persisted a V3 terminal and claim with canonical evidence,
  and recalled it through the normal grant. A foreign author learned nothing;
  changing oracle-only fields left ingress byte-equivalent. The probe exited
  2 because the same authorized source still got unavailable from the public
  terminal outcome lookup. Legacy admission reads a legacy generation
  manifest; V3 writes a different verified terminal closure. Record this as
  a concrete adapter gap, in addition to policy coverage and telemetry.
  [Local probe](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-probe/probe.py)
- An isolated writer implemented the fully committed V3 lookup as a bounded
  prototype in a detached local clone. The exact terminal verifier used
  one read snapshot and joined the retained source fence, namespace, typed
  terminal request, completed lease, locator and canonical digest. A
  credential-free probe through the normal public entrypoint proved the
  authorized terminal digest, denial before terminal verification for a
  foreign scope, denial of a substituted locator, and stable durable bytes.
  All 31 focused legacy admission and graph checks passed. The patch is
  pending independent review. It covers the fully committed disposition;
  the remaining benchmark dispositions, ranking and transport telemetry
  still need a supported design. [Prototype output](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-verified-outcome/probe-final.log)
- Independent review found current-consent and suppression release failures
  on the proposed public success path. The existing Hermes ingress resolver
  can mint scopes from previously issued evidence after the host lease
  expires. Separate source-ID checks omit retained snapshot directives and
  task suppression. Index, profile and terminal currently come from
  separate reads, and a missing V3 manifest may reach legacy fallback.
  Keep the prototype in scratch. A production reader needs proof of the
  current host lease, full typed admission scopes and fence before outcome
  access. Use one verified snapshot for source, profile, generation and
  closure, then the governing suppression and release guard. Verify which
  terminal grammar applies and reject invalid paths with the same
  content-free response.
- An independent scratch wheel captured seven SDK dispatches across six
  controlled cases using the unchanged January 2026 ownership statement
  from policy seed 11, `source_trust_conflict`. A valid candidate
  committed and recalled through the authenticated reader. Replay made
  zero new calls, and every foreign read was empty. A bounded per-run
  receiver distinguished legitimate abstention, malformed JSON, failed
  schema and quote validation, and both attempts of a retried provider
  error. Fourteen focused tests and Ruff passed. The SDK substitution ran
  without network access. The candidate patch changes installed profile
  source fingerprints, so its upgrade path needs qualified
  consent-sidecar rollover. The seed-7 scenario in the future of the
  host clock also showed why world time and real lease time require
  separate authorities. The full runner still needs a caller, an
  attempt-to-source accounting join, and supported trust, task,
  as-of, and ranking reads.
  [Wheel probe](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-transport-evidence/clean-wheel-probe.log)
- Two isolated installed clock probes varied only the typed recall
  reference time. A real-time grant authorized a January claim lookup
  immediately before and after the claim, which became visible only
  after its assertion. A grant lifetime derived from the simulated
  January date was expired and produced no receipt. The future claim
  from seed 7 was hidden at the real recall date and became visible at
  the later simulated reference time under the same real-time grant.
  Foreign reads remained denied. The existing stock prefetch helper
  uses one argument for both the grant lifetime and reference date.
  [Past probe](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-transport-evidence/clock-past.log)
  [Future probe](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-transport-evidence/clock-future.log)
- Keep one verified durable terminal per admitted extraction and join
  its individual provider attempts. The current runtime report projects
  one dispatch-shaped row and one terminal outcome per extraction.
  Expanding retries by duplicating that row would count the intermediate
  retry as another terminal. Aggregate actual extraction dispatches and
  structured-query dispatches for provider denominators. A denied
  preflight or unavailable credential contributes zero calls. A
  wire-valid response with invalid evidence is a successful provider
  call and a failed semantic validation. A valid empty response is a
  successful call and an abstention. Count fallback only at its actual
  owner. The committed V3 source result's internal attempt placeholder
  cannot supply those measurements.
- A credential-free family diagnostic preserved all 75 original
  observations and three checkpoints from seed 11, replicate 0,
  `source_trust_conflict`. The current host admitted nine direct
  assertions and produced 12 mocked dispatches, three fully committed
  terminals and six evidence-only terminals. It lacked authority to
  attest 43 observations' original roles and 23 observations' declared
  low trust. All three real-time grants yielded authorized receipts
  at the unchanged world checkpoint times. Each result was lexical
  and carried the previous owner's assertion, with no typed directory
  citation or current-owner conflict evidence. Every foreign-author
  read was empty. The approved checkpoints remain failed. The
  diagnostic emitted no certificate reports.
  [Family results](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-trust-family-diagnostic/final-results/diagnostic-summary.json)
- Production changes, live dispatch and a certificate remain downstream of
  reviewed design and local proof. The complete local Durable Storage pass
  precedes any PR activity.

- The current follow-up established that the closed `ProviderOperation`
  mapping has no standalone tool result. The legacy delegation envelope
  binds a real delegator, task, and result. The fixture's directory prose
  cannot supply any of those authorities. The visible fixture also lacks
  an authenticated tool identity and stable external project coordinate.
  The current V3 planner allocates separate source-bound logical entities
  for ordinary independent assertions. The documented policy forbids
  canonical reuse from matching names alone. An approved fixture-side host
  authority needs an explicit tool invocation and independently grounded
  shared entity identity. Native trust arbitration already resolves a
  conflict once two eligible facts enter the same scope and subject slot.
  The deployed project rule has a single eligible authority rank.
- The current structured page can release claims and evidence under a
  scoped grant. Graph observation can verify typed provenance and trust
  closure. Neither is the complete ranked decision expected by the
  checkpoint. A resolved higher-ranked owner also does not create an open
  contested record. The benchmark needs a governed ranked read of the
  winning claim, its citation and the retained contradictory assertion.
- The unaffected clock prerequisite proceeds in the linked
  [checkpoint read implementation](governed-checkpoint-reads.plan.md).
- The release owner approved versioning the observable fixture inputs on
  December 1. Preserve the old corpus byte-for-byte for comparison. The new
  fixture supplies a host-authenticated invocation and the directory's stable
  scoped project coordinate. Generate that coordinate from independent host
  input, with a separate coordinate for Atlas Platform Service. Keep the raw
  observations, timestamps, trust labels, queries, expected results, matrix
  dimensions and thresholds. Bind the fixture version and exact new inputs to
  the resulting certificate. Authentication of the unverified report's source
  and project does not elevate the truth or rank of the report.
- A scoped tool result needs a closed verbatim admission route. The existing
  conversation snapshot operations are evidence-only in public provider
  ingestion. Delegation describes an authenticated delegator, task and
  result. Its retained envelope, decoded projection and message-admission
  identities do not satisfy the installed V3 preparation path. Retain those
  operations and reuse the verbatim governance path for the directory result.
  SIA-R22 freezes the existing `ProviderEvent` envelope and operation enum.
  The new source requires a typed host-only intake or an explicitly versioned
  separate envelope. Neither approach can add a hidden interpretation to an
  existing operation. Use the host-only boundary for the first checkpoint.
  The delivery-principal digest is part of the current V3 claim slot, so the
  user and directory events need a shared host delivery principal and scope.
  Bind the independent tool identity and invocation in authenticated source
  provenance. The production admission, canonical project binding, authority
  ranks, read channels and reporting must still be wired and verified.
- The isolated versioned fixture probe generated the existing policy worlds
  for all 40 seeds. For all 120 source-trust worlds it preserved the legacy
  scenario serialization, preserved the signed fixture input when oracle IDs
  changed, and rejected substituted tool result text and a copied receipt in
  another fixture partition. The same stable project
  reference joined the earlier user claim and directory result, a different
  reference represented the similarly named service, and the later unverified
  report kept its original trust. This exercises fixture construction and
  proof binding only. The scratch key and proof format are test inputs and
  do not grant a production principal permission to publish claims.
  [Fixture probe](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-directory-fixture-v2/probe.py)
  [Results](/private/tmp/memorii-v8-local-pre-push.g9QqIXI6/live-directory-fixture-v2/verification.json)
- A new detached V3 outcome candidate used one authorized JSONL snapshot to
  verify the current installed source against the canonical terminal ledger.
  Its keyless installed-wheel probe covered positive replay, foreign scopes,
  source and locator inconsistency, composed suppression and zero durable
  writes. The legacy admission suite passed 28 checks. Independent review
  identified three remaining requirements for that candidate: hold host
  consent across result release, perform source/task suppression before any
  terminal closure access, and preserve the normal prepared/pending response.
  It also established that the profile pin must join the verified selection
  and release, and that unrelated ledger decoding must stay off the legacy
  selection path. Renewing real Hermes consent after the final opaque
  authorization sample and before release reproduced the consent issue.
  This candidate remains outside the release workspace.
  [Installed terminal probe](/private/tmp/memorii-jsonl-terminal.UDwVCWpi/probe-final.log)
- The next detached candidate held the real consent lease across release,
  checked suppression before V3 dispatch and at release, and preserved an
  actual prepared operation's pending response immediately before terminal
  publication. The installed-wheel probe passed those cases. Follow-up
  review found a missing equality join from the retained signed release to
  the verified profile, plus a combined terminal control and manifest loss
  case with surviving terminal-only records. Both must fail closed before
  this lookup can enter the release branch.
  [Guarded terminal probe](/private/tmp/memorii-jsonl-terminal.UDwVCWpi/probe-guarded-final.log)
- The detached source now also requires the retained signed release digest
  to equal the installed verified profile digest. The source passed Ruff and
  diff validation. This one-line correction is newer than the guarded wheel
  above. The remaining incomplete-terminal classification still prevents
  adoption, and the detached suite cannot count as release qualification.
  [Updated scratch patch](/private/tmp/memorii-jsonl-terminal.UDwVCWpi/profile-bound-prototype.patch)
- The guarded detached source passed 47 combined admission and authority
  unit checks. Three further cases hit the sandbox's loopback bind restriction
  and passed unchanged on the localhost-only retry. Independent review of
  incomplete terminal evidence remains open.

## Directory source acceptance contract

- Verify the current authenticated host principal and enrolled directory
  authority, then join the receipt's invocation, verbatim source digest,
  source time, delivery, namespace and external project coordinate before
  retained replay or extraction. Reject reused invocation references with
  differing coordinates or bytes, receipts from another scope, and declared
  tool roles without authenticated host evidence.
- Preserve one governed publication owner. Project the typed admitted source
  as a tool result and retain its unmodified bytes, real message admission
  identity and replay-verifiable evidence. A directory receipt alone cannot
  change a claim. Use an explicit project identity binding, a reviewed policy
  rank, and the existing authority and interval arbitration.
- Keep fixture trust scores and production authority distinct. Of the 120
  policy source-trust worlds, 28 assign both the earlier user assertion and
  newer directory result a score of four. Include that family in the proof.
  The directory's authority must come from its enrolled project-owner policy
  and authenticated source provenance. A declared fixture number cannot
  elevate a runtime source or attest a lifecycle transition.
- Exercise the old claim, exact directory result, and later unverified
  report under current scoped reads. Require the directory claim and exact
  source evidence as the current answer, with the unverified report confined
  to typed contradiction context. Verify before and after the authority
  transition on the same host clock and forbid any foreign-scope release.
- Generate the approved comparison corpus through its existing entrypoint.
  Give the new corpus a content-bound fixture version when the production
  path consumes the receipts. Bind that version to every replicate report and
  require its exact match at aggregation. Keep fixture evidence independent
  from credentials and from provider dispatch counts.

### Canonical project identity

The host receipt binds an invocation or an observed user-source reference to
one source-grounded project subject. The exact mention and role must join
the consumed source bytes and the retained message identity. An event-wide
project key cannot establish the identity of the owner or other mentioned
entities. Authentication of the observation and identity does not authenticate
any claim asserted in it.

The existing `AliasRevision` can carry an external identity in a reserved
authority namespace. Scope the external key by enrolled directory, tenant,
and the stable fact visibility scope. Validate each delivery's full current
scope set separately. Treat the external key as opaque and keep the source
mention binding independent from display-name normalization. Tie the alias's
evidence to a typed, replay-verifiable receipt in the governed source envelope.
The first eligible ownership assertion publishes the alias and entity in the
same graph transaction. The later directory result reuses that verified graph
binding. A later unverified report can refer to it for conflict context under
the same scope and has no authority to create or change a binding.
The effective read set must seal the live alias, target identity and lineage
on reuse, and prove absence before first publication. Extend the current
typed V3 reservation and graph compare-and-set to cover the exact alias key.
The installed reservation shape currently covers entity coordinates only.
Concurrent legitimate first uses must converge on one binding. Reject
ambiguous, stale, substituted, or cross-scope evidence without allocating a
substitute entity. Preserve the existing planner behavior for sources without
external identity evidence.

Use the existing V3 identity planner and graph publication owner. Its current
ordinary path allocates source-bound entities, while correction and retraction
have a separate existing-target path. Neither a source-local external-ID enum
nor external registry type evidence proves a cross-delivery identity by
itself. The new path must join retained source evidence to exact graph alias
evidence before it can use an existing canonical entity.

## Verification boundaries

| Required behavior | Verified evidence | Required production-bound check |
| --- | --- | --- |
| Original inputs remain reproducible | Original serialization stayed byte-identical in the 120-world fixture probe | Compare canonical generated inputs and policy settings independently in both fixture versions |
| Tool custody and exact project binding | Signed test fixture rejects changed bytes and uses an independent project coordinate | Normal enrolled host intake rejects missing, expired, substituted, replay-mismatched, or cross-scope receipts before any model dispatch |
| Canonical identity and authority | Existing interval and trust replay tests passed 93 checks | Demonstrate separate same-name projects, one qualified directory transition, a retry with no second source, and the original unverified contradiction context |
| Time and release authority | Installed clock regression proves independent real grant time and semantic reference time | Prove scoped citation and contradiction release at each exact checkpoint, with change to consent or suppression during a read |
| Terminal lifecycle and telemetry | Detached JSONL probe and scratch transport observer prove partial paths separately | Verify the current host grant, complete typed result, actual per-attempt accounting, and original terminal disposition through the integrated entrypoint |
| Statistical qualification | 239 deterministic contract and runtime tests passed | Run unchanged 40-seed by two-replicate policy against one exact clean reviewed revision and aggregate a certificate with the exact fixture version |

## Extraction model selection

The deployment publisher selects the exact provider release of GPT-6 Luna,
retains the provider evidence that the identifier is immutable, and records
the identifier and evidence SHA-256 in the pinned `launch.json`. The machine
attests both values in verified production ownership intake. The installed
resource policy binds the model and release SHA-256 with the measured prompt,
schema and component files. The scenario egress grant and SDK request must
use the exact configured identifier. A returned response naming a different
model or omitting the model cannot be accepted. A failed connection with no
response remains counted as an attempt. The installed runner and publication
gate check the exact model through the verified execution identity.

An operator can switch extraction models without changing the installed
wheel by publishing new deployment and authority material. Each run uses
one independently pinned execution identity. Hermes keeps its shipped
profile. The structured-query lane keeps its own `MEMORII_LLM_MODEL` choice.
Corpus, fixtures, judges, required family coverage, dimensions and thresholds
are preserved. Prove selection and denial with controlled installed transport
before launching a paid replicate.

## Next action

Continue through the [governed implementation plan](governed-live-certification-implementation.plan.md).
The shared governed path has passed representative controlled checkpoints
from every family, including the protected directory read with exact citations.
The full matrix needs the measured Luna deployment and live provider execution.

## Earlier implementation evidence

- Certification covers Memorii's full memory-evolution runtime. The installed
  Hermes entrypoint supplies the bounded V3 lookup and real-time read-grant
  checks. Keep the shipped Hermes profile's support scope. The benchmark needs
  a framework-neutral composition with supported owners for ownership,
  preferences, belief ranking, and execution continuation.
- The versioned generator emits signable directory invocation declarations
  alongside the original corpus. The authority fixture owns the scoped
  external project ID and the distinct service ID. The fixture signature
  covers the exact observation binding and partition. Independent review found
  two fixture verification gaps. The corrected tests reject alternate scope
  or observation position and distinguish generator configurations. Neither
  the fixture key nor its receipt authorizes a production write.
- The comparison against the original `a3d18a5f` generator covered all 40
  policy seeds, 1,000 worlds and 120 source-trust worlds. The complete world
  JSON plus newline stream was byte-identical, with SHA-256
  `08c63aa9caf71d4af71f07bf9f700accd4cdb8666da55217bb1102a2f60af64b`.
  Both generators used policy digest
  `b61c0f0bf72e09093613a5aa96c8356ee00e7e33bbae6a02271562153d6630a4`.
  The new unsigned host input stream SHA-256 was
  `00ca0c9d8db25398f903b6aa0804439540eee13d3401a8a8072e8212a732f406`.
  All 1,000 declarations bound the original observation and verified with a
  controlled fixture key. This comparison does not produce a certificate.
- The policy CLI was exercised from the working-tree wheel with a controlled
  SDK substitution. Seed 19, replicate 0 failed before transport because
  the runner still requires the retired writer-safe preplanning provider
  composition. OpenAI SDK client initializations were zero. No checkpoint
  report or certificate was produced.
- The directory checkpoint needs an enrolled host intake, an exact scoped
  alias reservation and graph CAS, a directory authority and egress policy,
  and a typed attributed-report read under the same scoped grant. The older
  ownership, the exact directory citation, the later unverified report, and
  the as-of clock must all be visible to that proof. Actual per-attempt
  provider artifacts and certificate fixture binding remain downstream.
- PR Gates for `a3d18a5f` completed successfully in run `46583950302`.
  The working delta has no exact release revision. Its full Linux Durable
  Storage suite, a new push, hosted PR Gates, and the 40-seed by two-replicate
  live run have yet to start. Signing follows qualification.
- The protected directory diagnostic has produced both original ownership
  terminals and a scoped read with exact owner and report citations. A
  fresh installed `run-replicate` on the retry wheel still fails before
  provider dispatch. The legacy runner requests `memory_evolution_service`
  for extraction, graph audit, and checkpoint reads. The current protected
  reader supports ownership facts. Scoped belief reads and continuation need
  governed owners, including a V3 planner path for the branch observations;
  the installed target planner currently leaves action and identity targets
  unresolved. The task-scoped scenario requires separate ownership scopes
  for its original statements, rather than the native preference contract.
