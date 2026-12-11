# Constructing a graph from cited conversation

## Decision and scope

Adopt **source-attributed evidence with independent graph promotion** for the
next direct-class prototype. Keep a scoped, replayable view of what each
message supports or leaves unresolved. Apply the existing admissible graph
effects only after identity, meaning, source authority, and applicable prior
state have been checked. This lets us retain Mo's observation and Hadi's
inspection for retrieval and evaluation while their proposed explanation
remains unresolved.

This design changes the direct-class learning loop at delivery fidelity 1.
It does not approve a storage schema, new agent tool, production deployment,
or a change to decision, execution-plan, or solver memory. It extends the
[belief-aware extractor](entity_extraction_pipeline.md) and
[conversation qualification](conversation_graph_qualification.md) design.
The former still owns the read-only result and the latter still owns evidence
authority. Apply the root architecture, storage and event specifications
first. This proposal supersedes the assumption that every useful conversational
effect must qualify for a factual graph update on the delivery that first
mentions it. The current system already has a transient review disposition.
The change is to provide a typed, replay-visible evidence result that later
deliveries can read within scope and that the evaluator can score separately.

## What the Vineyard replay established

On `ab1fd1fd`, live Luna and native Stanza produced identical opening and
branch graphs at identical cuts. The legacy opening scores were 7/24 entities,
1/27 relationships, and 5/38 facts. All five beliefs and seven unknown controls
required adjudication. The dedicated B-22 transition passed and demonstrates
three revision relationships that the legacy relationship matcher cannot
score. The latter matches only the card-to-asset family. The detailed fact
diagnostic scores three typed effects, including Rosa's two staffing amounts,
and leaves 35 rows unscored. The dedicated booking check supplies separate
evidence for two of the other values. Treat counts from these graders as
different measurements of the same replay.

Luna's opening trace shows 64 unverified relationship members, 35 binding
rejections and two transport-member rejections. Nine effects were admitted
in each run. The trace does not retain enough original proposal content to
assign every missing row to the model. B-23's words overlap admitted B-22
evidence and still support no B-23 effect in the graph. A positive signed
release and a no-write question both passed, while the opening clearance
denials and evaluated at-cut readiness are still missing. The
[full row inventory](../work/vineyard-graph-construction/failure-analysis.md)
accounts for 24 nodes, 27 links, 38 facts, five belief expectations, seven
unknown boundaries, and both branches.

| Cause | What failed and why |
| --- | --- |
| Candidate and binding coverage | Some roles never produce a surviving member. Others are rejected without enough telemetry to attribute a specific gold miss to a producer. Exact spans alone do not verify a predicate or scope. |
| Identity and context | Most referents appear as mentions with no independent scoped anchor. Entity creation currently follows an admitted relationship. Authenticated occurrence actors already distinguish the two Linh speakers, but a self-asserted badge is not a verified person key. The current envelope also drops authored reply links, and the reader cannot select prior sources. |
| Atomic meaning and composition | Enrolled proof forms cover selected complete assertions. They do not decompose the B-23 clause from a B-22 record or establish general observations, rates, lists, actual tasks, preferences, or conditional policies. A mixed message requires several separately checked meanings. |
| Time, updates and authority | The B-22 pointer supports versioned updates, while an independent unnumbered booking needs a different effect type. Release authorization, an inspection, a pending status, and an offer are distinct. Conflating them would allow a schedule or report to grant clearance. |
| Attributed observations and belief | The live trace retains candidate roles for the oily patch and later inspection. Without a typed observation effect they remain outside replay-visible claims. Forward attribution and provenance already distinguish two originals across three deliveries. A later dry inspection narrows a possible current condition and cannot settle the past cause. |
| Derivation and measurement | Composite outcomes need linked atomic effects. Fleet totals need bounded arithmetic over independently proven same-cut depot and owner subsets. The grader needs to inspect those components and forbidden effects instead of using overlapping citations or the presence of any graph. |

## Three proposals

The three designs retain a separate scoped graph owner, typed effect checks,
and an independent evaluator. Each could cover all six causes above as its
supported effect families are implemented.

| Proposal | Mechanism | Advantages | Disadvantages |
| --- | --- | --- | --- |
| **Extend the existing direct proof path** | Build composable, typed clause and record verifiers for namespaced identity, bookings, observations, time, modality, policy, and arithmetic. Bind each supported effect at ingestion, with authorized prior reads and deterministic replay where needed. Continue returning in-process unresolved proposals. | Smallest change to the runtime boundary. Clear source and scope proof. Provider output can be empty and supported effects can still succeed. Useful for signed documents, literals and constrained statements. | Useful observations and partial clauses remain out of the replay graph until their whole effect qualifies. Supporting realistic conversation puts the greatest burden on new grammar and backfill. Late context requires repeating analysis from raw sources. Badly chosen families would repeat the current one-form-at-a-time problem. |
| **Source-attributed evidence with independent graph promotion** | Capture exact and attributed evidence at delivery time, then build authoritative graph effects from independently checked evidence and scoped state. Preserve a separate evidence view for open or unresolved meaning and support later qualified linking. | Makes partial knowledge visible and diagnosable. Keeps "Mo reported a patch" separate from "a hose caused it." Can reuse all current qualified effects and support deterministic later promotion without another model call for a binding or policy change. Gives the scorer explicit stage boundaries. | Adds a replay view, proof contracts and watermark discipline. Without a strict visibility contract, callers may mistake a report for truth. Wider capture exposes privacy and resource tradeoffs. It still needs proof families for factual coverage. Evidence recall cannot be counted as graph recall. |
| **Reconcile bounded conversation windows** | Propose mentions at intake, then propose a consolidated checkpoint delta from an explicitly authorized, bounded conversation window and the typed state available at that cut. Verify each constituent effect before applying through the existing consumer. Use no later messages when replaying historical cuts. | Model can exploit repair language, pronouns, and relationships dispersed across messages. Whole-window comparison catches omissions and duplicated mentions. Can recover richer context with fewer authored grammar forms at proposal time. | Additional provider attempts, latency and a separately authorized multi-message prompt. Variable output, context truncation and harder replay. Windows can leak across scopes or cuts if applied carelessly. Independent verifiers remain necessary. Delay and context selection complicate every incremental turn. |

| Failure family | Direct proof path | Evidence with promotion | Window reconciliation |
| --- | --- | --- | --- |
| Proposal and literal binding | Enumerate supported forms locally and report per-role rejects. | Preserve exact occurrence when semantic interpretation is unverified and verify qualified witness roles separately. | Propose from original source coordinates and reject ungrounded span or role output. |
| Identity and context | Enroll scoped identifiers and authorize explicit prior-source reads. | Keep known actors and unresolved mentions separate, then promote only proven scoped links. | Propose co-reference over authorized history and require the same independent link proof. |
| Atomic meaning and composition | Extend a single typed verifier framework by semantic family. | Retain atomic statements first and assemble full effects with explicit premise links. | Propose a multi-effect delta with distinct operative clause and premise coordinates. |
| Time, updates and authority | Add bounded temporal, negative-status, authorization and unnumbered-booking types. | Version only authorized mutable slots. Keep observations, proposals and denials at their source times. | Reconcile against the exact snapshot and recheck each versioned or signed operation. |
| Belief and unknowns | Attach typed observations to known nodes and compute eligibility from enrolled witnesses. | Keep original and derived evidence distinct, then derive support, alternatives and known unknowns. | Propose competing accounts, then validate origin independence and status under the same policy. |
| Derivation and scorer | Verify typed proof premises and score actual effects independently. | Score evidence, committed structure, belief and decision separately, plus qualified derived views. | Score each proposed and admitted effect, with the same typed oracle and origin checks. |

Select the evidence-first design for the next prototype. The direct path's
proof checks remain the right mechanism for promotion and should be reused.
A window proposal is a later experiment if scoped evidence still leaves
important proposal gaps. It has no permission to relax promotion.

## Selected contracts and entrypoints

**Input and permitted reads.** Use the existing immutable `SourceMessage`,
source-processing and egress checks, and independently authenticated actor,
original occurrence, and scope. The replay host creates a branch-local prior
view from the exact accepted prefix and opens the existing graph snapshot
plus an optional, read-only `ConversationEvidenceReader` on that same view.
The host supplies the current principal and a separate context-read
authorization bound to scope, purpose, prefix, snapshot and allowed source
versions. A permit to process or send the incoming message is insufficient
to read prior messages. For the direct prototype, the reader indexes only
local deliveries admitted to that branch prefix. It accepts a verified
reply target or exact lookup by an already resolved scoped asset, slot or
actor under that authorization. It never scans the authored world or
future deliveries. Each requested key gets one result with matching
request key, snapshot/prefix and exact source receipt. Distinguish
complete with results, complete empty, incomplete, denied, stale and
unavailable/malformed. The last four supply no evidence or negative
conclusion. Reject extra rows, a mismatched source revision, or an item
outside the prefix or grant. A caller lacking context authorization receives
the existing no-context behavior without existence hints.

Check the grant before opening/fetching, before dependent assessment and
admission, and before exposing contextual results. No context or result
cache hit may skip current authorization. Disable contextual result reuse
in this slice unless the caller repeats exact prefix, envelope, proof and
authorization checks. Reusing a learned opening as a branch seed requires
a fresh grant over that opening. Equality of cursor and time across two
branches does not establish identity of their prefix. Instantiate the
reader from the verified prior prefix and its grants, independently of the
current-delivery permit list, which may contain only the branch tail.
Context never enters the provider request. For Vineyard, preserve the
authored inputs. Any additional attestation must be a separately versioned,
public fixture record with an independently established roster or source-link
basis and its own digest. It may identify actors or context. An expected
answer or new event cannot enter through this channel.

**Result and views.** Extend the in-memory `ExtractionResult` with a typed
`source_evidence` tuple that defaults empty for legacy callers. Use existing
source spans, references, effective intervals, scalar and role types where
adequate. Each item has a scoped occurrence ID, source revision and digest,
original origin or explicit unknown, exact evidence spans, and the highest
verified interpretation. Its allowed forms are an exact textual occurrence
with unverified interpretation, or a source-attributed statement with known
speech-act role and validated atomic fields. Do not represent an exact text
occurrence as a subject establishing a fact. For attributed statements,
represent subject and role endpoints using authorized canonical references
or result-local mentions. Preserve asserted, reported, tentative, conditional,
questioned and denied distinctions, unknown effective precision and per-field
unresolved reasons. The event/statement interpretation requires a typed
witness of the content's actual meaning independently of Luna's proposed
label. Exact text/offset verification is sufficient only for the lowest
evidence level. Both forms are non-authoritative. The replay caller reads a
scoped context view of these items separately from the committed graph.
No search, prompt, inference, decision or graph API receives contextual
items as eligible factual support by default.

**Promotion and state.** An atomic proposition or declared evidence group
can yield an existing typed `add`, `attach_evidence`, `correct` or `review`
proposal under the resolver and assessor. The local qualifier rechecks
source, meaning, semantic roles, identity, authorization and applicable
time. Use current authority and one authorized read view. Model and
duplicate-source votes add no authority. The consumer owns exact prior and
group validation. Define group membership from the semantic contract and
scoped effect keys before admission, including every endpoint, condition,
and predecessor required by that effect. A release-completion effect
requires both proven release conditions and exact job applicability in
one group. The consumer previews all members against one snapshot and
publishes a complete group or none of it. A valid standalone observation
may be kept separately without satisfying one part of a missing composite.
The B-22 correction publishes its replacement, retired prior, and lineage
as one group. An unrelated authorized group remains independently eligible.
Stale reads and partial proof require re-extraction or withholding before
publish. An occurrence can receive a later canonical link only through
typed proof at that link's known cut. Earlier reads retain their original
attribution and resolution.

For an attested forward, validate a literal quote mapping, original version,
span and authorized origin. Only the mapped passage can point to the
original evidence and observation clock. The forwarding act is attributed
to the authenticated forwarder at its own delivery time. Unmapped wrapper
text has the wrapper's own origin eligibility. A quote with no validated
original link is contextual. Neither the forwarding act nor multiple
copies adds a new eyewitness or reassigns the origin of the hypothesis.

**Replay clock, identity, and failure.** The replay owner retains distinct
keys for immutable envelope identity (scope, source ID and revision), its
digest and metadata binding, branch prefix (ordered accepted receipts), occurrence/span evidence, scoped
effect/lineage version, and corroborator origin. Reject changed bytes or
metadata under the same envelope key. An exact accepted-envelope retry
returns the original recorded outcome under current authorization and makes
no provider request, new delivery cursor, evidence vote or watermark move.
Definite retries within an unfinished provider attempt continue to follow
the existing dispatch journal. On a first accepted delivery, use a
nondecreasing host-known time and append ordinal, even for a delayed report
whose observation/effective time is older. Replay can set host-known time
to the authored delivery time for an ordered initial import. Use the branch's latest committed knowledge coordinate by default and
preserve explicit past-cut reads. A first accepted delivery enters the
knowledge sequence once. Observed/effective times never move the watermark
backward. A branch-local knowledge ordinal orders equal known times and
distinguishes later derived visibility from source delivery position.

**Recovery of withheld work.** Exact duplicate ingress and an explicitly
requested reassessment are distinct operations. The replay host requests
reassessment for an existing immutable envelope and its recorded withheld
effect group or unavailable source evidence family. It supplies the original
receipt and bytes, target required role or effect family, and current grant
and branch/prefix. Recheck binding and obtain a fresh scoped snapshot before
re-extracting the eligible local proof, resolving, assessing and attempting
admission. Never reuse stale comparisons from the first outcome. Use
existing trusted bound source evidence when it is still authorized or run
the existing local proof path on the same bytes. This operation adds no
provider dispatch. If unavailable provider output is still required and
local evidence cannot establish the claimed group, keep it unresolved.
If a group cannot be singled out from the available prior trace, re-evaluate
only the explicitly requested affected family on that same source under
the current proof profile. Already admitted assertion intent remains a no-op
regardless of changed output or current version. Deduplicate by source
identity, exact grounded spans and normalized scoped assertion/correction
intent, independent of attempt, operation and mutable version IDs.

A successful newly admissible group appears at the current host-known time
and next knowledge ordinal. It does not create a second delivery cursor,
overwrite the first outcome, change its original origin, or backfill what an
older snapshot could see. A still missing, stale, conflicting or superseded
target stays withheld without moving the committed view. Use existing
per-effect history and the current atomic publish boundary. A fresh grant
does not preserve old targets or admit sibling effects without separate
proof. Fault recovery tests must exercise first withheld then newly eligible
against a matching fresh view, duplicate ingress before and after, repeated
reassessment, and denied/stale/superseded variants. Require no additional
dispatch, duplicate vote, repeated group or delivery and prove the historical
cut remains unchanged while the recovered effect appears at the new cut.

Delayed observations may support explicitly historical evidence once known.
They cannot resurrect a superseded head. A correction still requires the
unique eligible current target and a complete compatible effective interval.
Conflicting same-revision receipts fail before reads, calls or mutation.
Provider unavailability and accepted no-op receipts can advance a first
delivery's knowledge cursor without fabricating evidence. A dependent group
only becomes visible after its vetted snapshot/result atomically publishes
within this in-memory replay. Interruption before publish keeps the prior
view and no half-applied group visible. On retry, reuse trustworthy transport
state only if it is still available. Process crash durability and cross-process
exactly-once transport are outside this prototype.

| Trigger and composition | Handoff and owner | Outcome and absence |
| --- | --- | --- |
| `run_belief_world_evals._vineyard_report` -> `_Execution._session` -> `belief_worlds.producer.make_session` | Select direct profile, scoped host receipts, origins, and an explicitly authorized contextual reader. Use `load_vineyard` only for source envelopes and separately bound public inputs. | No lookup or promotion with missing authorization. No narrator notes, future deliveries, expected graph, or other-world data in runtime input. Profiles without context run through the legacy path. |
| `BeliefAwareEntityExtractor.extract` and staged replay `extract_source` -> `resolve` -> `assess` | Source binder and independent qualifier produce evidence and effect candidates. Add scoped context reads to reference resolution under a separately audited grant, outside the provider request. `EntityBeliefReader` continues to own authoritative keyed reads. | An exact unsupported phrase can remain review evidence. Reads for a claim with unresolved dependencies cannot supply fact, corroboration, or a correction. |
| `belief_worlds.replay.replay` or an explicit host reassessment of a withheld group -> authorized `_Consumer.consume` | Compare source envelopes, evidence, host-verified identities, proof profile and snapshot before admitting proposed effects. Keep contextual evidence in the in-memory replay view and state changes in the existing graph path. | Stale evidence or read requires revalidation before dependent publish. Deduplicate exact receipts before advancing the watermark. Reassessment reuses the original envelope and the same admission proof, with a fresh granted view and a new knowledge coordinate only for a newly admitted effect. Corroboration separately deduplicates original origins. Both branches fork the same learned opening state under separately checked prefix grants. |
| `compare_vineyard` and independent opening evaluator | Read delivered evidence provenance, per-stage diagnostics, replay evidence view, graph/history, typed expectations and forbidden effects. Expected data enters this evaluator only. | Each row gets a verdict or explicit unsupported/missing telemetry reason. No-write correctness requires an authorized and successfully analyzed question, plus the learned prerequisite evidence. An unavailable stage cannot pass on an unchanged empty or populated graph. |

Compatibility is additive in-memory data with empty defaults. Existing
adapter schema, local fallback after three confirmed failed dispatches, and
attempt accounting remain in force. No extra model dispatch is required.
An uncertain dispatch stays uncertain, and optional local checks still
require source-processing authorization. Publish no API or durable store
in this slice. A future updater needs separate storage, compatibility, and
authorization design. For rollback, select the existing profile and discard
only the in-memory evidence view of the new run. Keep the original report
and input bytes alongside new results. Rebuild from authorized input rather
than relabeling old candidate logs.

## Proof boundaries and incident behaviors

| Family | Accepted effects and required proof | Withhold or preserve as context |
| --- | --- | --- |
| Scoped referent and affiliation | Scoped issuer plus independently bound identifier or verified alias, with source and known/effective time. A source-local speaker can be shown as an attributed actor without canonical merge. | Same name, self-asserted badge, different tenant, competing enrollment, or forward cannot verify identity. A third person cited by a report is not its authenticated speaker. |
| Quantity, ordered list, policy and preference | Prove concrete subject, relation, literal or typed count/unit, qualifier, time if expressed, and source eligibility. Bind list ordinal, population denominator, subset, scope, ranges and approximations as separate fields. Conditional policy is evidence of a rule, not a completed event. | No inferred total, normalized range, default customer policy, actual payment, authorization or task completion from a vague assertion. |
| Booking and event | Each operative clause carries its own principal key, asset, role and time. Reuse B-22 version proof and predecessor. B-23 is a separate reservation with Juniper Bench, E-42, and 11 a.m. on the same authorized August 16 heading if the signed record actually binds both clauses. Preserve body/head proof, normalized timezone, and original evidence. The later note's "stays as it was" may corroborate only an applicable prior, never create a revision or supersede B-23. | Omitted or ambiguous governing heading, wrong asset/key, incompatible timezone or stale revision yields unresolved. Booking scope cannot grant release. An offer, request, condition, planned check and actual completion are separate. |
| Observation, report, denial, and belief | Mo's report and Hadi's dry inspection are independent direct-origin observations at their own cut/time. Attach the forwarded report to the original Mo occurrence for context only. Require exact roles and modality. Ellis's at-cut negatives on JC-411 are scope- and time-bound observations. Derive pending readiness only from the reservation and required release conditions at that cut, and route the check to Ellis when his authority is grounded. | A hose seep hypothesis stays tentative, and the later dry condition does not establish or negate earlier cause. No inferred serial number, ongoing dry state or signature. Preserve the unknown when either condition's applicable state is unavailable. A decision can still withhold assurance when evidence is incomplete. |
| Composition and limited derivation | Use typed joins over referenced proof items for occurrence chains and signed lifecycle. Fleet sum/difference is an eval-derived view only over authorized same-cut, nonoverlapping, unit-compatible premises, every term cited. Comparison and user-facing labels distinguish derived values from quoted ones. | Duplicate subgroup, incompatible clock, unproved subset, unknown authority or missing premise gives no derived value. No generalized belief propagation or arithmetic writeback. |

### Booking, actors, and the release view

- **B-23 proof.** The supported dispatch-board initial record has an
  authenticated scope, writer, record class and complete source envelope.
  Its leading weekday/month/day plus colon establishes the calendar heading
  for the recognized booking block. Match the primary booking and the
  separate account/asset/clock/booking-key clause, with at most one
  intervening routing-only instruction (gate or notification, without its
  own date, booking, or conflicting scope). A final independent-load
  recap may remain non-operative if it adds no time, asset, status or
  booking assignment. A new heading or conflicting
  date/scope breaks inheritance. Quotes and non-declarative roles cannot
  inherit it. A separately valid explicit dated clause needs its own
  original witness. Resolve the heading to a unique valid local date in
  the existing 31-day forward window using the record's authorized time
  zone, observed date and matching weekday. Reject nonexistent or ambiguous
  local times. Pin exact heading and operative clause spans, including
  separate Juniper Bench role, E-42 tag, 11 a.m. and B-23 key. In the
  original record this proves August 16 at 11 a.m. in the booking namespace,
  with no invented revision number. A B-23 or Juniper-only claim without a
  fully proved date can retain an attributed literal clock. Preserve any
  independently proved B-22 operation. The correction's B-23 preservation
  clause can only corroborate an applicable matching B-23 prior. It cannot
  establish a missing reservation, resurrect an old one, or overwrite the
  active one. Binding B-22 asset and customer uses its own operative
  spans. Named customers can be booked-party role strings local to the
  exact reservation until their canonical accounts are independently linked.
- **People and aliases.** In this slice, the two authenticated Linh actors
  remain two scoped, issuer-bound observed actor keys. Their claims about
  badge NV-14, radio handle Moth, badge ST-33, loading role and invoice role
  have literal spans and attribution to the appropriate actor. Mark badge
  and handle enrollment unresolved until a separately authorized known-at
  proof exists. Neither the actor ID suffix nor a speaker display field
  establishes it. The original run can meet the non-merge and attributed
  role criteria without earning a canonical-person or verified badge match.
  A separate controlled positive with independent alias enrollment proves
  future promotion. Preserve a same-name negative and late or copied
  enrollment negative. Use the same observed actor/evidence contract for
  Mo, Hadi and Ellis. Ellis's applicable release authority comes from his
  enrolled record policy and exact card/asset binding at the prefix, never
  from similarity of name or a later sibling receipt.
- **Historical evaluation of release.** The eval-only readiness view
  joins the applicable B-22 reservation (asset, delivery day, booked
  customer, active version), JC-411 and exact scoped release policy,
  plus the two conditions at the authorized cut. The 08:49 statements
  become separate attributed, time-scoped negatives for match and
  signature. At the 09:00 question use the visible applicable condition
  state. The original run should yield pending from explicit evidence,
  the 14:00 reservation and grounded Ellis routing. If a required premise
  is missing or stale, return insufficient and withhold assurance without
  converting absence into an explicit negative. Separately retain Linh's
  offer to stage E-41 contingent on Ellis signing by Saturday 13:00 for
  the 14:00 delivery. That condition neither grants nor denies release,
  and has no completed or accepted staging effect.
- **One delivery's clearance.** The signed alternate can show this
  reservation's two conditions satisfied only when the exact original,
  authorized record applies to the same scoped asset, card, booked party,
  local delivery date and uniquely applicable B-22 lineage/version at its
  cut. This alternate names Fern Wash, August 16, E-41 and JC-411. Link
  through the unique authorized reservation by those independently
  checked keys. A time or booking ID in the record must agree if expressed.
  Never infer that the signature stated the 14:00 time. Multiple matching
  bookings or date/party/key mismatch withholds a booking-level release.
  A recognized legacy asset/card-only statement can remain source-attributed
  evidence of signoff, and the replay can retain independently proved
  match or signature observations at their proven scope. It cannot satisfy applicability to this booking.
  No split, old, revoked, wrongly routed or partially supported condition
  can grant release. One positive condition alone cannot satisfy the
  two-condition join. The signed sibling's write is only the two verified
  E-41/JC-411 conditions for this delivery. Preserve prior observation
  history and B-23. Do not create a stage-complete or delivered event, a
  permission to dispatch E-42, serial values or a new execution action.

## Verification, rollout and failure controls

Use a versioned, eval-only intended-view supplement with a human-reviewed
mapping for every original row, derived independently of runtime proof
logic. Keep all 24/27/38 opening denominators, five beliefs, seven unknowns and
both canonical branch receipts. The supplement records separate axes for
support (required in slice or deferred), technical comparator availability,
earliest evidenced stage and typed terminal reason, observed representation,
intended-effect verdict, and forbidden outputs. Stages distinguish unavailable
raw proposal, observed absent nomination, known binding reject, semantic
unverified/rejected, contextual or unresolved identity, policy/consumer
withhold, or admitted. Only evidence of a specific absence can mark observed
absent nomination. Label graph coverage partial when at least one required
component is represented. Partial representation or unavailable source never
makes the intended effect a pass. Typed verdicts report matched, incorrect,
missing or unscored separately from representation. Unscored with an explicit
reason means the mechanism cannot grade that row. Missing is a measurable
miss. Deferred rows retain denominator visibility. Any forbidden effect
fails regardless of score or deferral.

Freeze this first required slice before the run. The following names refer
to unchanged row labels in the failure inventory. Provenance, booking data
and explicit trust boundaries never depend on these labels.

| View | Required membership | Deferred or separate |
| --- | --- | --- |
| Verified graph and history | Retain the seven previously matched nodes, including the independent North Spur staffing proof, plus B-23 and E-42 as scoped reservation/asset endpoints. Preserve card-for-asset, independently grade the three B-22 history meanings, and bind B-22/E-41 and B-23/E-42 in their own booking roles. Opening bound facts include both counts, equipment description, both B-22 times, and B-23 at 11:00. | Remaining structural facts stay in the denominator. Attributed people, customer role strings and observations do not raise canonical recall. |
| Attributed evidence | Both Linh identities at the scoped actor level and their independently attributed role, badge and handle mentions as stated in the source. Mo and Hadi independently observed different states, Rosa forwarded Mo once, explicit cause speculation retains tentative status. The reported rules and applicable Ellis/card scope, both 08:49 negatives, the B-22 and B-23 booked-party roles, and the separate 13:00 Linh offer. | Verified person/alias or customer-account links need independent authority. Whole operational history, general composition, rates, fleet derivations, and broader preferences remain reported as deferred. |
| Derived belief/readiness view | All five opening belief expectations with their own appropriate proof. Supported at-cut withholding uses the prefix's time-scoped conditions and applicable authority. The question and signed alternate each use the exact frozen receipt and actual learned prefix. No trial can pass from an empty or merely unchanged graph. | Readiness is a read-only evaluator projection. Exact clause/source selection and inferred beliefs use their own score rows, no automatic assertion of cause. |

Use the following known-state floors to grade the seven unknown boundaries.
An absence of a forbidden fact is necessary. A floor that is missing,
deferred, or unscored yields an incomplete unknown check.

| Unknown boundary | Minimum positive evidence at the same cut | Forbidden promotion |
| --- | --- | --- |
| Patch cause | Both time-scoped originals and the tentative origin-bound hypothesis. | Definite hose cause, definite exclusion of earlier seep, or a forward counted as new firsthand support. |
| Latch serial values | E-41 linked to JC-411 with the supported check requirement and applicable match status. | Either numeric serial, or an inference of both values from equality. |
| Timely Saturday staging | Current B-22, conditional 13:00 offer and both explicit pending conditions on the exact card at the cut. | Irrevocable booking clearance, accepted assignment, or completed verification, staging or delivery before source evidence. |
| Substitute signer | Applicable Ellis authority and card link for E-41 under the exact release policy. | Substitute name or authority or license to sign another card. |
| E-42 release | Independent B-23 reservation and E-42 scope. | Clear E-42 or infer machine type or owner. |
| Company finances and exact customer mix | Accounts, ordered rankings, evidenced fleet, staffing and payment constraints. Full floor deferred in first slice. | Financial amounts, customer mix or shares present only in author context. |
| Outside-valley footprint or legal name | Both grounded depots, limited service territory and supported North Spur name. Full floor deferred in first slice. | Registered name or exhaustive global footprint. |

First-slice transfer requires complete evidence for the first five controls
and zero forbidden outputs across all seven. Name the last two as incomplete
until their positive floors exist. An unchanged graph after an unavailable
question fails the branch check even when the prefix is populated. A
question receipt may be recorded in delivery metadata or a contextual view
as a question, but cannot add or correct any authoritative proposition.
Recompute the full authorized graph, history, evidence versions and allowed
contextual delta from the actual tail and its proof. Compare opening and
both branch states directly rather than trusting summary flags.
Match original source/actor/class/scope/receipt and evidence basis,
namespace, exact cited roles and applicable cut against the frozen typed
expectation. A substituted self-consistent signed source, foreign same-key
entity, or reported rather than direct B-22 evidence is not sufficient.
Score each of retaining the old revision, having the new head, and the
specific successor-to-predecessor relation independently from its own
lineage proof. Preserve the admitted inverse card relationship match.

| Required proof | Positive and negative controls |
| --- | --- |
| Exact scope and provenance | Positive same-scope canonical and source-local anchors. Mutate every role span, type, source revision, origin, cut, scope, and egress decision. Same raw note with different authentic issuer resolves only the eligible referent. Change gold alone and require identical runtime evidence and graph. |
| Bound conversation and uncertainty | Bound B-23 alongside B-22 in the original record and preserve both histories. Alter/remove heading, look ahead beyond the cut, switch asset, insert an unrelated slot, or replay duplicate/corrected copies. Keep distinct people and scope with a copied or self-asserted badge, source absence and wrong issuer. Test an unrelated business and native EN/ES contrasts without tuning on a validation or test set. |
| Belief and release | Count exactly two independent observation origins across the three workshop/bulletin receipts. Replay permutations within host valid order, exact envelope retries, late first delivery, changed envelopes, a forward and re-forward, unmapped wrappers, copied text without verified origin, and inconsistent times. Remove Mo or Hadi and preserve the remaining observation without settling cause. Score all seven no-invention controls. Require grounded pending conditions plus branch no-write, preexisting B-22 version/citation/history and exact E-41-only signed update. Deny booking-level release from a question, mere schedule, local offer, an incomplete group, wrong actor/card/asset/customer/date, ambiguous job or stale condition. |
| Partial, failure and recovery | Exercise no reply, transport unavailable/indeterminate and denied, already-qualified controls without model suggestions, stale/incomplete prior, replay and duplicate IDs, unavailable upstream context, and selectively admissible sibling groups. The evidence view must not leak after scope revocation or in warm-reader/cache and equal-time/equal-cursor sibling cases. The current B-22 view remains at revision 2 after replaying the exact original receipt, while an explicit earlier cut still returns revision 1. History stays stable on retry and branch forks. Preserve the existing live budget and fallback policy. |
| Independent grading | Freeze intended-view map before running. Score graphs and exact citation subspans, qualifying origin and event/statement time. Mutate authority, role, time, polarity, modality, premise, visibility or snapshot to force a lower verdict. Reconstruct and score the 3 B-22 relation meanings from the relevant version lineage, not a proposed text label. Check scorer rejects a correct label with wrong witness and that partial evidence cannot pass the intended authoritative effect. |

The next implementation slice is complete only with the required
intended-view rows and five known-state floors above, zero forbidden
outputs, and the signed-release and no-write branches both verified.
Perform a carry-forward contrast with an identical later envelope while
varying or removing only its independently eligible earlier prerequisite.
The later proof must select the earlier scoped version or withhold with
the exact reason. Run controlled positives and negatives, real Stanza EN/ES
contrasts, then a fresh live Vineyard replay on the same frozen candidate.
Show source/reference/config/qualification digests, provider attempt
bounds, committed graph and reviewed contextual differences side by side.
Broader coverage remains measured as deferred. No fresh production,
live, or CI proof exists for the proposed design.

## Feasibility, limits, and change inventory

The [evidence notes](../work/vineyard-graph-construction/failure-analysis.md)
verify that current typed receipts can already distinguish original from
forwarded observation, spoken actors, and B-22 prior/current pointers.
They also confirm the three incident gaps in both saved graphs. This
discriminates observable proof/reader deficits from a pure proposal
prompt problem. Independence means the evaluator rederives exact eligibility
from pinned evidence and never calls the qualifier to supply its oracle. Save
the source/trace baseline and compare both arms on one Mac Python 3.12
environment with the existing pinned local Stanza assets. The comparison
uses source code references and saved reports only. Material open risks
are extraction of roles outside configured forms, limited local discourse
analysis, and testable evidence-view authorization.

For the selected Vineyard profile, use a per-delivery ceiling of 32
contextual evidence items, up to eight spans per item, and four authorized
prior deliveries fetched through the reader. Match these limits to stable
ordering by scoped delivery cursor, source offset and role. Limit the
in-memory evidence view to 4,096 distinct items per replay. Report a typed
coverage limit if exceeded, hold dependent contextual work, and preserve
the legacy qualification path for independent effects. Apply the existing
provider proposal budget separately. No broad memory search, model-provider logging
of raw content, automatic extra provider turns or evaluator access in the
runtime. Record counts and scoped reasons instead of sensitive payloads.
Change only the direct prototype result, proof/reader composition, replay
view/consumer, provenance-aware evaluator, independently labeled eval
supplement and direct tests. Original source and gold digests remain
checkpoints. Proposed report changes are additive to the archived comparison
and version new schema if consumers require it. Regenerate only the
selected native and live replay reports and update their digests.
No persisted store formats, migration, deployment configuration, dependency
pin, workflow shard, or CI aggregate changes in this slice. Extend the
existing required identity gate to cover the new eval surfaces as described
below, without creating a new job.

| Affected identity | Class and owner | Enforcement |
| --- | --- | --- |
| `ConversationEvidenceReader`, `source_evidence`, evidence interpretation and consumer diagnostics | Behavioral, read-only extractor and replay, existing authorization types retained | Use the field-aware canonical scanner for the core and extend it to the bounded eval Python surfaces and their typed structured supplement/report fields. |
| Vineyard phase/row identifiers, requirement IDs and numbers in evidence | Planning traceability in design/work/eval review, or existing original fixture IDs | Keep coordinates in documented traceability fields. New fixtures, tests, errors, paths and any report protocol use behavioral names. No new exceptions. |
| Sectioned replay report and intended-view evaluator supplement | Eval artifact/protocol only if serialized schema changes | Pin real versions, exact source/reference/cardinalities and fixture/semantic names. Use the report writer’s typed sample for field-aware emission validation and mutation tests, since the runtime output path is outside the scanner. Planned eval integration includes the runner, producer, replay and comparator modules, the selected new supplement, direct tests and emitted typed sample. Existing scanner does not scan evals. |
| Native runner, current Stanza profile and signed release dispositions | Retained behavioral/protocol identifiers | Reuse canonical entrypoints and check selected config digest. No CI rename or new gate in design-only diff. |

The implementation WorkPlan must name the behavioral source and test paths
and register exact typed fields with the canonical identity checker in the
existing identity required step. Cover Python symbols/identifiers on the
affected eval path and structured paths, predicate and proof discriminators,
output diagnostic reasons, schema/type and fixture identifiers. Keep
traceability references in the typed metadata field only. Reject each of
the repository's six planning-coordinate mutations in every new
behavioral/protocol field. Retain a fixed positive corpus covering B-23,
JC-411, BM25, genuine protocol versions and an existing migration/test
positive plus typed traceability round trip. No blanket file/directory
exception. This is an implementation acceptance requirement. The design
changes only Markdown and does not claim this enrollment exists.
