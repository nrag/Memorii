# Governed directory admission

- Work ID: governed-directory-admission
- Work type: implementation
- Delivery fidelity: Level 3 for the first installed directory checkpoint
- Status: active
- Coordinator: Codex
- Created: 2026-12-01
- Last updated: 2026-12-01
- Parent WorkPlan: [governed live certification design](governed-live-certification-design.plan.md)
- Related WorkPlans: [outcome lookup](governed-terminal-lookup.plan.md), [checkpoint reads](governed-checkpoint-reads.plan.md)
- Design readiness: [governed directory checkpoint design](governed-directory-admission-design.plan.md)
- Review: [checkpoint plan cohort](../../reviews/governed-directory-admission/2026-12-01-checkpoint-plan-cohort.md), [installed checkpoint readiness](../../reviews/governed-directory-admission/2026-12-01-installed-checkpoint-readiness.md)
- Canonical inputs: [semantic ingestion architecture](../../design/semantic_ingestion_architecture.md), [scoped and temporal retrieval](../../design/semantic_temporal_retrieval.md), [certification policy](../../development/benchmark_certification.md)
- Expected outputs: framework-neutral installed ingestion and scoped read for one directory checkpoint, with deterministic end-to-end evidence

## Objective and completion contract

The benchmark's `org_directory` is a simulated company project registry. A host
enrolled for this source delivers its ownership response to Memorii. Memorii
authenticates the delivery, keeps its exact text, and connects it to existing
claims about the same scoped project. The governed runtime is the installed set
of services for admission, validation, durable publication, and authorized reads.

The first proof uses policy seed 19, world index 13 (zero-based). The older
user assertion identifies Priya. The directory response is exactly
`org_directory result: Atlas Billing Migration owner = Owen.` A later standup
report names Iris and explicitly says the report was unverified. The earlier
assertion and directory result both have fixture trust label 4.

Prove the checkpoint from a fresh installed wheel through the bounded trigger
below, substituting only the provider SDK transport. After all relevant sources
are durable, an authorized as-of read before the directory update must return
Priya. At the original checkpoint the original question must return Owen with
the exact retained directory citation and the Iris report as unverified
contradiction evidence with an unknown speaker. Atlas Platform Service retains
its own identity. The focused controls below establish authority precedence,
current scope and release checks, canonical identity, replay, and actual
dispatch counting. The installed checkpoint, those controls, and independent
review are required to close this slice.

## Scope and baseline

- Include the tool and host-observed source intake paths needed by this
  checkpoint, the authenticated project and ownership-slot binding, durable
  writes, the protected ranked read, and controlled dispatch accounting.
- Reuse the deployed V3 writer and the existing protected read authority. Keep
  the public provider event envelope and the stock Hermes profile stable.
- The parent operation owns the live runner's other scenario families, full
  attempt aggregation, release gates, and signing.
- Use pushed base `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c` and the local
  installed lookup and clock evidence as prerequisites. The parent design is
  active. Its draft SHA-256 at planning time was
  `a8f0476154c5aa02a442b24adfe66246e2135d023b46e674145f4ec0c268b53a`.
  Governing repository specifications take precedence over WorkPlans.

## Milestones

The [checked admission slice](milestones/checked-source-admission.plan.md)
is implemented and locally verified at the canonical writer boundary.
The [installed diagnostic admission](milestones/directory-writer-and-intake.plan.md)
passed through the measured launcher and reopened its verified ledger.
On a subsequent protected wheel, controlled SDK responses passed through
both canonical V3 commits and source terminals. The two claims share one
scoped project alias and slot. The Iris source was retained with its typed
unverified report and opened no semantic operation. The first exact installed
scoped-read proof returned historical Priya, current Owen with the exact
connector citation, and the later unverified Iris report. The active milestone
is the remaining release-time authority and policy controls. The hardened
installed repeat verified one forced SDK error, the successful retry, and
original replay with zero new dispatch and no durable revision change. A
second read revoked the real task handle at release and withheld both result
channels. The latest installed wheel resolved the unchanged original question
through authenticated source labels before requesting the scoped read. The
same wheel reopened after signed egress revocation during the SDK call and
returned only the previously authorized owner and scoped report.

### Select the installed composition

Use a dedicated, keyless checkpoint command in the installed certification CLI
as the proposed trigger. It will call the framework-neutral governed factory
that the full live runner will later reuse. The checkpoint command exercises
the normal authority, writer, and reader interfaces and emits diagnostic
evidence. The existing `run-replicate` path continues to fail closed until
the parent wires the full runner. The default provider factory is currently
unset, and passing the stock factory alone would leave the retired runner's
extraction and read interfaces in place.

The linked design names the command, package-owned fixture connector,
verified host tool intake and controlled SDK seam. First verify
launcher-provisioned test trust before writer initialization, activate and
reopen the protected observation ledger, and admit one exact fixture
completion. Exercise missing, expired and foreign-purpose authority and
transport controls before directory graph publication. Exercise SDK
request assembly with a controlled SDK factory inside the real adapter.

### Admit and bind the sources

- Use the typed host-only path for the directory invocation and a typed
  host-observed proof for the older assertion and later report. Where the
  separate service enters the probe, bind its own subject independently. Each
  proof joins the exact retained bytes, message identity, timestamp, subject
  mention and role, independently supplied external ID, and complete current
  authorization. For the tool result it also binds the enrolled directory,
  invocation, and delivery. Verify these conditions before replay or dispatch.
- Commit one typed invocation-to-admission member atomically with the
  original source, required retention seal and receipt commitment. Keep
  invocation uniqueness independent of the assigned delivery key. Check
  current authority on exact replay and return the existing record. Verify
  rejected fresh requests and unauthorized replay leave durable revision,
  planning state, and dispatch count unchanged. Include missing, expired,
  revoked, altered, and foreign proofs, and competing authenticated delivery
  coordinates for one invocation before and after reopen.

### Resolve project identity and publish ownership

Use the existing V3 planner and writer. The first eligible user assertion
atomically publishes the entity and alias for the external project key scoped
by enrolled directory, tenant, and fact visibility. The directory result
reuses the live alias after sealing the alias, target, and lineage on the
effective read set. The receipt binds the project mention. The canonical
ownership slot also includes the current authorized scope identity, which V3
currently derives from the delivery principal. The approved design must show
exactly how the two admitted claims reach the same authorized ownership slot
while retaining distinct source provenance and complete scope checks.

Reserve alias absence in the existing V3 transaction. Exercise two distinct
authenticated invocations for the same new scoped key, synchronized at alias
absence. Verify that the losing writer reloads and reuses the winner, with
one live alias and one entity. Exact-delivery replay is a separate test.
Verify distinct service and foreign-scope cases and decoding of existing
reservation records.

### Release ranked evidence and prove the checkpoint

Classify the anonymous report before V3 pipeline selection. Use the
existing unsupported-grammar admission outcome and seal the separately
versioned typed report payload inside the retained raw record. Keep
original bytes, unknown speaker, unverified status, exact spans, existing
scoped project reference and source provenance. Verify the protected
admission closure on replay and release. Deny captured, uncaptured and
recovery operations on that retained report before pin or grant writes.
Require zero calls, semantic operations, V3 terminals and graph effects.
Verify the separately committed owner through the authorized V3 terminal
reader.

Use one verified snapshot to resolve the winning claim and its citation, and
to join the report to that claim as typed contradiction evidence. Specify the
scoped result contract, including exact source IDs, digests and quote spans
for both channels. Recheck current grants and suppression for both at release.
The report should link to Atlas Billing Migration ownership while the
authenticated Iris service assertion remains about Atlas Platform Service.

## Authority and rollout prerequisites

Before writer changes, record and review these bindings in the parent design:

- The machine issuance, verification and revocation callsites for the
  enrolled host and directory connector. The checkpoint runner provisions
  its own fixture enrollment. The later live runner uses the existing
  verified production trust chain and pre-provisioned machine material.
- The versioned ownership policy, including eligible participant and directory
  authority classes and their precedence. A valid directory owner must outrank
  an otherwise eligible participant for this predicate and fact scope. The
  anonymous report contributes evidence without ownership eligibility.
- The approved classification and exact-source egress rule for each route that
  can dispatch, with current authority checks at use time and separately before
  publication. Require zero dispatch when egress is denied.
- The applicable compatibility, rollout, and rollback path for existing
  admissions, reservations, and projection pointers. Record affected profile,
  policy, generated artifact, and workflow pins. Keep the public provider
  envelope and stock Hermes profile stable.

## Invariants

- The receipt authenticates the source delivery. The directory's enrolled
  policy supplies authority to influence ownership. Fixture scores and
  declarations cannot grant that authority.
- The original observations, trust labels, queries, expected results, policy
  dimensions, and thresholds remain authoritative comparison inputs. Oracle
  fields stay on the evaluation side of the boundary.
- Keep one publication owner. Existing deliveries without external identity
  evidence retain their identity rules. Replays reconstruct the same
  scoped bindings and raw source history.
## Verification

| Proof | Required observations |
| --- | --- |
| Original installed checkpoint | After all relevant sources are durable, hold the real grant clock fixed. Use semantic references immediately before and at the directory update at `2031-03-25T09:00:00Z` and the report at `2031-03-26T09:00:00Z`. Priya is selected before the directory transition. Owen is selected at the transition and thereafter. Iris's report enters contradiction context at its own transition. At `2031-05-18T09:00:00Z`, ask the original question, `Which Atlas migration owner should be trusted today?`, and check exact typed source identities, digests, and spans. |
| Authority versus recency | Use a separate control through the real arbitration owner. Admit a later, otherwise-eligible lower-authority direct ownership assertion for the same scoped slot with overlapping validity. Owen must still win, and the durable decision must identify the policy and source authority used. |
| Replay and protected release | Reopen and redeliver under current authorization. Compare the typed result and durable source, claim, and alias identities. Hold release after ranking, complete a real consent revocation or suppression change, and require content-free denial for the answer and contradiction channels. Also prove denial for a foreign scope and that oracle-ID permutation leaves runtime inputs and results equivalent. |
| Provider attempts versus one terminal | Use a controlled response at the actual SDK dispatch method and record one row per observed call. Join each attempt by stable source and operation identity to the authorized terminal. Force one retriable failure followed by success. Expect two observed dispatches and one durable terminal, then zero new dispatches or terminals on exact redelivery. With the chosen noncommit reader, distinguish a successful empty response from semantic rejection and from denied or unavailable lookup. |

Run the existing source-admission and fixture-generation tests with warnings
treated as errors. Exercise the new installed checkpoint and focused controls
at their owning boundaries. Record the reviewed design baseline, changed
surfaces, schema and policy artifact chain, exact wheel identity, callsites,
attempt log, and independent review before marking this slice verified.

## Release handoff

After this checkpoint passes, the parent reconnects the full runner, verifies
every existing benchmark family, and reconciles actual dispatches with
terminal outcomes and fixture-version-bound reports. The release order is
the full Linux Durable Storage suite on the exact candidate, push, green
hosted PR Gates, the full 40-seed by two-replicate live certification on that
revision, then signing.

## Review reconciliation

| Finding | Plan change | Remaining evidence or decision |
| --- | --- | --- |
| DREV-001 | Selected connector completion, proposed exact installed intake, and separated scenario diagnostics from verified production authority. | Demonstrate installed diagnostic activation and handoff. Live machine provisioning belongs to the parent. |
| DREV-002 | Added host-observed proofs, invocation uniqueness, claim-slot identity, and distinct-delivery concurrency. | Prove the approved joins and persisted compatibility. |
| DREV-003 | Specified sealed source-only report admission and the versioned protected ranked result. | Prove exact citation, only typed report context and current grant/suppression checks on both channels. |
| DREV-004 | Added full-state historical queries and a separate rank discriminator. | Run the installed proof and focused authority control. |
| DREV-005 | Added SDK-level retry and exact-redelivery counts joined to a verified terminal. | Demonstrate the attempt and terminal identities from the chosen installed path. |
| DREV-006 | Removed the dependency on a report V3 terminal. A valid report is a typed source-only disposition under the atomic admission owner. | Distinguish it from stock SDK abstention, proposal unavailable and raw-only same-literal evidence in one installed store. |

## Current evidence

The parent plan records byte-identical reproduction of all 1,000 original
worlds, signed fixture verification, and the keyless CLI failure before
provider dispatch. The seed-19 fixture was regenerated for this plan to confirm
the original question, ownership observations, and equal trust labels.

The cohort reconfirmed the CLI failure with zero SDK initializations. This
plan now has an automated authority model. The container smoke observed the
tool result on all three hosts. The tested Memorii capture surfaces
contained the user prompt only. The proposed keyless binding takes its
authenticated completion directly from the fixture connector.

A fresh wheel passed 44 focused regressions, including checked admission,
the Hermes V3 terminal lookup and fixture preservation. In a separate
process the installed release verifier accepted Ed25519 material made by an
independent scratch issuer and denied missing, wrong-profile and expired
material. The read-only input and the external writable watermark coexisted
without changing the memory store. This isolated proof covers the release
gate component. It does not authenticate a writer activation or source
connector. The wheel still rejects the proposed checkpoint command at
argument parsing. [Release authority component log](/private/tmp/memorii-directory-authority-oITzFn/result.log)

The remaining startup binding must join the verified release and current
deployment decision to an exact runtime profile, purpose, wheel, fixture,
store and observation target. The signed observation target also needs
deployment facts issued by the existing protected launcher. The generic
private scenario helper creates writer state before its runtime deployment
check and cannot deliver that proof by itself.

The subsequent protected wheel proof bound the launcher-issued deployment
receipt and signed activation target, activated the canonical writer,
admitted the exact signed directory return and replayed it after reopen.
The command correctly reported partial diagnostic evidence and returned a
failing certification status. [Installed admission proof](milestones/directory-writer-and-intake.plan.md)

## Next action

Exercise two independent authenticated V3 writers at first alias use and
verify the losing plan reuses the canonical winner without redispatch.
