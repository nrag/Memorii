# Retrieval-first memory for message-backed questions

**Design target for a Level 2 trial.** The planner should help a reader find
the original messages needed to answer a question, including the ones that
would change the answer. A message remains findable when extraction fails.
Finding a message proves that someone said something. The appropriate domain
owner still decides whether the assertion can be treated as true or acted on.

This is the detailed contract for [the specification, section 10.6](memorii_spec.md)
and [storage, section 1.4](memorii_storage_details.md). Current interfaces keep
their behavior. The trial is opt-in and disabled until implemented and separately
authorized. Three choices about the reader's context remain open. The system
must be able to run comparisons without deciding them for users.

## A question that needs several messages

Suppose dispatch asks whether it can promise a customer a rescheduled delivery.
The booking changed twice. A technician recorded a repair. A colleague
forwarded a concern. A release officer may have signed a separate document.

1. Search for the requested item and the customer's words. Keep literal
   identifiers even if entity recognition fails.
2. Recover the revision that supersedes the first booking, the applicable
   release rule, the report behind the forward and any release tied to the
   same item. A different item's signed release cannot establish this one's.
3. Keep these sources connected. Four copies of the booking cannot replace
   the one message that could establish permission. The report and its
   forward share one origin.
4. Give the reader the text, attributable identifiers, times and uncertainties.
   With only the booking, it can report a time and say clearance is unverified.
   With a matching authorized release it can report the release within its
   scope. Neither answer resolves the cause of the reported problem.

These are examples of dependencies, never a business ontology, search template
or evidence key. The same distinction applies to a price quotation and its
approval, or a proposed meeting and its cancellation.

## What the experiments establish

The direct English Vineyard pilot used 25 shared messages and two mutually
exclusive endings. Each of 30 questions saw one 26-message history. A complete
selection contained at least one whole accepted set of sources. This is an
offline measurement. No production stage knows those sets.

| Input to the reader or search stage | Complete at 6 | Complete at 12 |
| --- | ---: | ---: |
| Earlier SQLite reranker with annotation hints | 25/30 | 27/30 |
| PostgreSQL BM25 | 23/30 | 24/30 |
| ColBERTv2 | 23/30 | 27/30 |
| Fused lexical and token rankings | 23/30 | 26/30 |
| With pointwise Qwen3 reranking | 23/30 | 26/30 |
| With cross-message expansion and reranking | 23/30 | 28/30 |
| With conditional score and predicate retry | 23/30 | 28/30 |

Before final pruning, each expanded pool of 18 contained a complete set.
The retry triggered on 14 questions, caught three of seven misses and admitted
zero more messages. Even scoring every message independently produced only
23 complete sets at six. The different lexical engine and annotations in the
SQLite experiment prevent attributing its advantage to the database alone.

| Same six sources within each pair | Correct content | Correct given a complete selection | Correct with required citations |
| --- | ---: | ---: | ---: |
| PostgreSQL, Luna | 23/30 | 21/23 | 21/30 |
| PostgreSQL, Apple | 14/30 | 13/23 | 12/30 |
| Required sources only, Luna | 28/30 | 28/30 | 28/30 |
| Required sources only, Apple | 22/30 | 22/30 | 19/30 |

Luna attached a correction to the wrong revision even with evidence available.
A correct answer can also lack its required citations. Keep those failures
separate. A larger pool could introduce distracting evidence. We have no
reader result for handing it all 18 messages in this comparison. The measured
730 query-message pairs cost 716 seconds of CPU inference in aggregate. SQL
timings used cached scores. Cost per live request, multilingual transfer,
performance on long histories and the best reader remain unproven.

The [design record](../work/retrieval-first-memory/design.plan.md) identifies
the saved results, limitations and comparison controls. The experiments justify
testing connected sets of evidence. They do not establish a winning backend,
a fixed context size or a requirement to use a particular model.

**Source coverage is different from sufficient proof.** In the signed-staging
control the rubric requires messages 24 and 26. They name Ellis as the
required signer but show the signature under an anonymous speaker without
a visible identity binding. The original grades above remain frozen. An
abstention there is defensible. That cell cannot diagnose a reader defect
or justify teaching the reader to guess an identity. Audit the displayed
evidence before using a comparison to choose a policy.

## Architecture and ownership

```text
Authenticated observation
  -> existing admission and replay owner -> verbatim record + committed receipt
  -> optional, rebuildable search projections over eligible sources

Question + host authority
  -> planner -> scoped source snapshot and knowledge cut
  -> lexical hits + optional token, metadata and annotation hits
  -> fused candidates -> linked evidence pool -> bounded selection
                                   ^                   |
                                   |-- scoped retry ---|  only under a declared policy
  -> validate originals and release -> evidence packet -> reader

Independent typed memory reads -> domain decisions with their own authority
```

**Memory formation.** The router and write owners decide admission. The
transcript retains original text and provenance. A projection can accelerate
search without committing semantic memory. Qualified claims, episodes and
confirmed preferences keep their own write, revision and suppression paths.
A graph, a complete set of extracted entities or a continuously updated world
summary is unnecessary for message recall.

**Retrieval.** The planner chooses domains and limits for the intent. The
directory or equivalent installed registry resolves a partition and its search
backend. The authorized source reader defines the eligible universe. Ranking
can order, group or request more within it. It cannot add permissions.

**Reasoning.** The reader receives a bounded packet and owns interpretation.
The caller decides whether to request a separately authorized structured
decision. [Temporal retrieval](semantic_temporal_retrieval.md) owns structured
resolution. [Scoped context](scoped_memory_context.md) keeps mandatory state,
artifact and constraint references ahead of optional evidence. They retain
their own budgets, status and snapshot identities. Never drop a mandatory
item to fit a message, merge independent reads into an allegedly atomic view,
or retry a failed mandatory or structured read through text. A task resume
still reads the persistent execution graph and the separate task-local
solver graph. A notification, a writeback or an action requires its own owner.

## Retaining and finding a message

Use existing authenticated admission, delivery identity, content comparison,
operation fence, protected writer and observation receipt. Preserve exact input
bytes and citation offsets under the existing encoding contract. Record a
correction as a new observation with its own receipt. Preserve prior events
and their effective history under [event replay](event_model.md). Explicit
redaction and suppression take precedence over historical reconstruction.

For the first binding, search eligibility starts with the committed observation
receipt and its matching, readable retained source. A retained source awaiting
observation is private. Its existing recovery owner can finish a recoverable interruption
under the same identity, subject to the task admission checks. Exact delivery replay yields one occurrence. Conflicting content
under the same delivery identity fails admission. Distinct deliveries with
identical wording stay distinct, including identical words in different tasks.

The existing command transaction counts distinct (source ID, source record
digest) pairs across **all enrollments for a task**. At 64 pairs a new distinct
pair fails with `resource_exhausted` before receipt commit, even if its bytes
were retained already. It remains private. Repeating that request cannot fix
a capacity refusal under the same limits. Report the refusal at admission,
with no automatic retry loop or new task to bypass it. Exact committed retry
still works. Distinct operations referencing one pair can yield multiple
receipts. Verify each receipt separately before grouping hits and preserve
each eligible occurrence internally. The query's receipt scan cap is separate.

A successful bounded search overlapping a new delivery reads the population at
one capture point. Every eligible commit visible then must be searchable in the
lexical channel, including a commit made while semantic extraction was down.
This is a visibility guarantee, never a promise that the record ranks highly.
A newer observation after capture belongs to the next request. Authority or
suppression changes can invalidate this read before release.

| Information | Authority and treatment |
| --- | --- |
| Source identity | Installation, repository, data generation, principal, client namespace, exact task and enrolled source, operation, source ID, receipt digest, source digest and write revision. Only the owner sees protected coordinates. |
| Text and origin | Original text plus available speaker, channel, role, language, thread, original message identity and transport-attested links. Preserve the distinction between a verified sender and a name quoted in a message. Missing metadata stays unknown. |
| Time | Server recording coordinate and retained time, optional source time and zone, optional effective interval, separately quoted event or due time with precision. Never infer a sender's clock from receipt time. |
| Search annotations | Optional typed mentions, exact spans, candidate types, properties or directed relationships with both endpoints, source references, model/version and qualification state. Span and source validation precede use. Discard invalid members. A grounded proposal can supply a hint locally, never a committed claim. |
| Lineage | Store source references separately from extracted links. Mark authenticated reply, forward or revision pointers distinctly from inferred similarity. Unverified names, shared phrases and nearby timestamps are suggestions. |

Keep declared language and original spelling. Use a configured language analyzer
only where available. Preserve a literal path for names, identifiers, mixed
scripts and unsupported languages. Normalized matches map to original ranges.
The existing [semantic ingestion rules](semantic_ingestion_architecture.md)
continue to govern promotion, including independent qualification, lifecycle
and transactional persistence. Search adds no proposer, grammar, ontology,
fallback authority or event kind.

## First binding and trust boundary

The first real integration is an **explicit operator-initiated local read**
of one enrolled source and task. This gives the framework-neutral planner an
existing, testable message authority. Other adapters must establish equivalent
authority independently. Automatic hooks, cross-chat search, background
monitoring and outward model calls are outside this binding.

Today `ProviderMemoryService.sync_event` can retain governed transcripts as
`INTERNAL_CONTROL`. Generic prefetch and scoped activation cannot expose
those rows. The existing native source recall validates observation receipts
and returns up to four recent messages. Neither surface implements this search.
Do not relabel internal rows, raise that recall limit, extend the optional
domains of `ScopedContextRequest` or treat read permission for a semantic
claim as permission to reveal its source.

### Two permitted input paths

| Path | Allowed work | Disallowed work |
| --- | --- | --- |
| Enrolled native user messages | Owner-initiated deterministic lexical, literal, metadata and link search. Use in-process memory, the enrolled language only if attested, and authorized fields actually present. A deterministic rewrite or follow-up can use literal terms in the permitted population. | No model calls, encoder, learned annotation, model rewrite, learned reranking, hosted reader, SQL inference or export to a second store. No use of existing semantic processing credentials. |
| Direct evaluation on approved synthetic histories | The same core search and selection interfaces, using an isolated history adapter with a declared branch, clock and exact visible prefix. Compare in-process lexical, disposable PostgreSQL, local models, annotation hints, score functions and separately authorized reader experiments. | No native or private records, combining branches, production grants, automatic ingestion or evaluation keys in any search or reader input. |

Native ingress currently seals local processing with model `none`. A capture
profile or the separate deterministic project producer cannot authorize another
purpose. Reject an incompatible native search profile before any detachment
or inference. A supported deterministic profile works independently. Future
native model channels would require new prospective source and current
purpose-specific authorization before use and through release. They are
excluded. Never migrate a retained record by reinterpreting its permission.
The synthetic adapter is evaluation-only and cannot be selected through a
host request. Only this adapter exercises the model comparisons in this design.

### Proposed operator binding

The following is **proposed wiring**. All existing methods and routes keep
their contracts.

1. At `RuntimeSidecar.for_managed_installation`, the operator explicitly
   installs one local search profile per eligible enrollment. Bind the exact
   credential identity, principal, installation/repository/generation, client
   namespace, agent where present, task, source kind and session, processing
   restriction (native deterministic only), backend, policy versions and hard limits. The profile narrows
   existing authority. It cannot grant access. Use an owner-supplied immutable
   process configuration, disabled at startup unless installed, with replacement
   or removal invalidating every outstanding permit. Require exact enrollment.
   No legacy grant factory, bypass mode or general service fallback.
2. Confine this entry to an operator-owned, one-request instance of the
   managed sidecar in the local operator process. The proposed
   `memorii-operator runtime-source search` action consumes the existing
   installation owner capability and exact enrollment credential via protected
   local inputs, never through the query, arguments containing secrets or
   host adapters. The operator checks `require_owner_capability` against the
   installation before constructing the instance. Require the owner principal
   to match the authenticated enrollment principal. Keep the owner proof in
   process. Supply the validated request itself as the only permitted request
   to this instance. No public listener or new host HTTP route. An ordinary
   native bearer alone cannot enter. The proposed operator-only handler binds
   the request bytes, owner capability, profile and enrollment to one invocation.
   Call `NativeSourceService.search` with the native credential, validated
   request and installed profile inside that invocation. Never accept a
   caller-provided flag as proof. No additional invocation or result cache.
3. In verified installation context, resolve current command enrollment and
   separate read grant, epoch, exact principal, active task ownership, source
   and session. Resolve through the enrolled native owner, including registered
   recovery custody when applicable. Require the current generation, grant
   authorizing this task,
   active mode, current host binding and unsuppressed scope. Match all profile
   coordinates exactly, including absent fields. Reject before lookup on
   caller failure. The registered managed partition is the directory equivalent.
   A caller cannot supply another namespace, origin, grant or store.
4. Map the question to `RetrievalPlanner.build_plan` with
   `ANSWER_WITH_USER_CONTEXT`, server-derived task/session scope,
   `include_raw_transcript=True` and candidates excluded. Execute only the
   transcript subquery intersected with the enrollment. No transcript plan
   means unavailable. The intent's other domains require independent reads.
   Inside one partition read transaction capture the current managed receipt
   namespace, task version and eligible observation population. Use
   `native_recall_candidates` in revision order with the authorized scan cap
   plus one as an overflow signal. Do not call the four-message recall method.
5. Have the provider source authority classify every observation under the
   same captured cut and current grant as defined below. Validate origin,
   complete receipt, operation, admission pair, source revision and canonical
   bytes. An excluded source contributes no candidate, pointer, statistics or
   exposed count. The hard receipt scan bounds physical verification work,
   including excluded rows. Scan overflow or uncertainty makes the entire
   read unavailable. Detach only verified material, then release locks.
6. Pass the query, immutable eligible population, time frame, policy bundle
   and remaining limits to the core retrieval owner. For each candidate and
   every annotation or edge require its entire authorized source closure.
   No opaque source bytes, vector or content may reach a remote backend.
   Materialize packet text from the captured originals. Check digests and
   ranges again. Skip an invalid optional hint, fail on a broken source.
7. Protect the local handoff under the [native release rules](native_host_memory_continuity.md).
   Extend the internal release-request union, live-recovery eligibility,
   command-source and read-grant matching and release permit for this typed
   operation only. Keep it out of the HTTP decoder and dispatch table.
   Use `prepare_socket_response` with the bound request, secret,
   non-mutating assembly and `mutates=False`. Assemble once outside any long
   read fence using the capture above. Bind the resulting coverage witness
   and the before/after authority samples to the permit. Require identical
   samples. Use the existing `socket_release` discipline on a dedicated
   operator-owned local socket pair inherited from the invoking trusted
   operator. Require the configured private peer and exact operator identity
   before work. Refuse an absent peer, ordinary terminal, file or network
   destination. Do not log the query or payload. Verify the frozen digest
   before sending and the permit and deadline before every nonblocking
   write. The receiver accepts only the complete length-delimited frame.
   Abort on drift, discard partial frames and never resume a partial transfer.
   Bytes already delivered cannot be revoked. Preserve lock order, revalidate owner
   capability and command and read grants, epochs, credential, active task,
   enrollment, publication, custody, suppression and profile revision.
   Cover every candidate dependency, including excluded rows and non-winners.
   Invalidate on drift, expiry, retraction or missing proof. A retry starts
   with a new authorization and snapshot. No change to existing socket
   routing, responses, chunk checks or two-second timeout.

### Authoritative eligibility

Today's `resolve_runtime_source` and `resolve_enrolled_runtime_source`
collapse several failures into the same denial. The existing recent-message
skip behavior cannot establish a complete search population. Require a
private typed classification inside the provider source authority before
that collapse. Use the same authenticated origin, operation fence, task
binding, ingress, finalized publication, source and index in the same read
transaction. Supply the single owner UTC capture instant for every row.
The existing public resolver keeps its opaque errors. The new path consumes
only these internal outcomes.

| Outcome | Required proof | Effect |
| --- | --- | --- |
| Eligible | Complete current binding, authenticated original admission pair and matching receipt, current visibility under the dedicated source authority, permitted modality, validity and suppression checks | Include authorized original and eligible metadata. |
| Individually excluded | A positively bound exclusion for this exact source, such as a current suppression directive or a proven expired interval. Require matching receipt identity and authority. A verified tombstone may prove suppression without reading deleted content. | Skip inside the owner. Disclose no reason, identity or count. |
| Indeterminate | Missing pair without authoritative exclusion, wrong digest or revision, unverified origin, malformed evidence, stale publication, ambiguous time, unclassified refusal or failed check | Abort the entire search as unavailable, even with other hits. |

A caller, task or enrollment denial rejects the entire request before per-row
selection. Never infer individual exclusion from a caught error. The first
binding accepts authenticated user conversation turns only. A new unsupported
source type is indeterminate. Keep a private coverage witness for the captured
population and its earliest time boundary. At release require unchanged
authority and source dependencies, and current time strictly before that
boundary. Any crossed validity boundary invalidates the read. No second
ranking under the original permit.

## Trial data contracts

Use closed, immutable, typed values with explicit owners under
[implementation rules](../IMPLEMENTATION_RULES.md). The following names
describe the proposed protocol. The initial binding needs no canonical store
migration. Reject duplicate keys at any depth, unknown versions, unknown
fields or enum members, aliases, coercion, invalid UTF-8, empty identifiers,
nonfinite scores and conflicting identities. No caller overrides, inherited
settings, executable expressions or implicit profile fallbacks.

| Boundary | Accepted form and outcome |
| --- | --- |
| Local request | Exactly `protocol_version` (integer 1), `task_id` and `source` as in the existing `NativeSourceRequest` including exact `NativeSourceScope`, and `query` (nonblank UTF-8 text bounded by profile). No model, ranking, IDs to fetch, clock, history or authorization fields. No control interpretation of the query. |
| Planning input | Host binding, intent, allowed domain and exact namespace, opaque capture identity, server UTC reference time, recorded cut, original query, language when verified, separately validated temporal and entity constraints if applicable, profile and remaining budgets. Never allow user text to select a protected scope. |
| Search candidate | One scoped source version, channel and rank, optional finite score, matched original ranges, trusted or proposed connection with supporting source IDs, generation and model identities. Multiple hits accumulate reasons. Repeated source versions coalesce by identity. A collision with different bytes fails. |
| Selection | Ordered groups of distinct candidate references with identified dependencies, unresolved needs and reasons for omissions. A record in several groups is emitted once. A selector returning unknown IDs, invalid evidence or an over-budget result fails closed. |
| Released packet | Success fields are `protocol_version` (1), `status` (`evidence` or `no_match`), `snapshot` (opaque per-read handle), `reference_time` (UTC), `messages`, `links`, `limitations`. Nonempty evidence requires at least one message. A no-match result has empty messages and links. |
| Message and link | Each message carries `source_id`, `text` (whole authorized original), `retained_at` (UTC) and `speaker`, `source_time`, `channel`, `language` (each nullable, verified display values only, source time includes offset). A link carries `from_id`, `to_id` and `kind` (reply, forward or revision) only for validated direction and two included endpoints. No inferred edge, internal receipt or hidden pointer is serialized. |
| Limit and failure | Limitations are a unique ordered list from `lexical_only`, `optional_channel_unavailable`, `context_limited`, `incomplete_support`, `follow_up_exhausted` in this order. Failures carry only version and status (`invalid_request`, `denied`, `unavailable` or `insufficient_budget`) within authenticated operator dispatch. Existing transport errors remain content-free. No IDs, counts, tokens, query echoes or timing breakdowns on failure. |

The packet's source IDs are canonical IDs authorized for this reader, bound
to that immutable version by the capture. Keep a request-local mapping for
citation checks. No durable retrieval handle, bearer capability or guarantee of
future access. A new read must prove authority again. Ordering is stable for
identical inputs and recorded scores, with ties resolved by canonical source ID
in ascending UTF-8 byte order. Keep readable chronology within selected groups
using retention order and ID. Versions, scores and trace data stay local.

**Time.** The initial binding supports the present recorded cut only. Capture
an owner UTC clock reading and current snapshot together. A question about an
old event can use currently available evidence. A historical as-known read
requires a separately supported immutable prefix and its own authorization,
otherwise unavailable. Never approximate it by a search on event dates.
Apply the cut before statistics, annotations, expansion and ranking. Check the
full dependency closure at the cut, including later-derived hints. Preserve
half-open validity, named anchors, timezone and date precision per
[temporal retrieval](semantic_temporal_retrieval.md) and
[memory from observations](memory_from_observations.md). An unresolved date
can support a literal quote, never a precise deadline. An overdue task does
not become completed by passage of time.

## Indexing and recovery

The baseline builds a lossless lexical view over the bounded authorized
snapshot on demand. This avoids a cross-database commit and makes a new
receipt searchable on its next eligible read. Tokenization must preserve an
exact literal channel alongside normalized terms. A nonblank query with no
analyzable terms still gets literal matching. Corrections remain searchable
with history. Refresh reads never use superseded versions as current claims.

For synthetic comparisons the backend is local PostgreSQL. Build a private, disposable
partition for exactly that snapshot, using full-text GIN for term candidates,
postings and length statistics for BM25 and optionally pgvector for token
neighbors. ColBERTv2 is a reference encoder. Retrieve candidate documents by
approximate nearest tokens and compute exact MaxSim within those candidates.
Measure approximation loss against exhaustive scoring on a bounded sample.
A single pooled embedding is a separate experiment.

* Use the authorized corpus for term frequencies, statistics, vector
  neighborhoods, caches and link traversal. Filtering a shared top list
  after ranking can leak information and displace eligible evidence.
* First trial uses request-private memory or an isolated local ephemeral
  database with no external consumers, durable backups, statement text in
  logs or shared cache. Owner-controlled storage must confine temporary
  files, indexes and recovery logs to the same disposable boundary. If this
  cannot be provided, use the local lexical path before sending data there.
* Build independent channels under a fresh attempt identity bound to the
  scope, grant epoch, capture, population digest, analyzer, model, tokenizer,
  projection version and processing policy. Each output binds the source
  version and exact span when applicable. Workers run outside the source lock.
  A channel is eligible only after a complete count and digest check against
  its declared inputs, including explicit absent annotations. Late, crashed,
  partially written, revoked or mixed-version builds cannot be selected.
* Publish once into this request's ready set. An identical worker retry is
  idempotent. Reject divergent duplicates. Fix the ready set before ranking,
  including explicit omissions. Fence late workers by closing the attempt,
  cancel them, destroy the partition on success, failure or cancellation and
  discard orphaned generations before restart. Refuse reuse on cleanup
  failure. A partial optional index is discarded as a unit. Recompute over
  the original authorized snapshot locally or explicitly degrade to lexical.
  Failed lexical coverage or lost authorization precludes a successful answer.
* A persistent shared projection, background backfill and incremental index
  refresh are later scale options. They would require durable publication
  watermarks, bounded lexical catch-up for gaps, deletion propagation and
  recovery across generations. They are outside this trial. No reliance on
  eventual refresh to repair a false negative silently.

## From a question to evidence

**Plan.** Preserve the original question. Keep exact identifiers, names and
dates. Separate targets, relationships, time comparisons, possible revisions
and uncertainties. An optional local rewrite may produce bounded independent
subqueries or dependent ones using literal hints from already eligible
messages. Retain the original search. A suggestion may narrow a subquery
but cannot change identity, intent, domain, grant, time frame or the active
population. Never interpret a user-supplied identifier as authorization.
Unsupported or ambiguous structured constraints retain their original status.

**Generate candidates.** Execute lexical and exact search regardless of
optional channels. Compare token similarity, approved metadata filters and
grounded annotation paths against that baseline. A missed mention or type
cannot veto a lexical hit. Union candidates by scoped identity. Preserve
channel ranks and paths before fusion. Reciprocal rank fusion is a trial
comparison, with all weights, bounds and tie rules recorded. Raw scores from
different channels are not comparable probabilities.

**Expand across messages.** Traverse authenticated reply, forward and
revision links in both directions when present. Discover additional
candidates by explicit shared identifiers, rare terms and bounded temporal
neighbors. Attach the reason and direction. Similarity can justify reading
another message, never inventing a link or merging people. Resolve each hop
inside the same eligible population. Deduplicate visits, preserve distinct
attributions and counterevidence, and track dependencies across paths. A
forward is evidence of transmission, not independent confirmation. Missing
metadata disables that path. It cannot be reconstructed from the answer key.

**Select and check.** Keep lexical hits and expansion results available to
the selector within the separate candidate budget. Estimate what each group
contributes to the question. Distinguish direct support, a connecting
identifier, contradictory detail and a later revision. Never declare a
packet sufficient just because several similar messages ranked highly.
A known required qualifier, negation, superseding correction or unresolved
contradiction must travel with the affected assertion, or that assertion
must be withheld or marked as incompletely supported. Unverified dependency
suggestions cannot turn into authoritative facts. If a known dependency
does not fit, record the shortfall. A packet may support a narrower answer.
If no relevant whole source fits, return `insufficient_budget`. Limitations
apply conservatively to the entire packet if the affected claim is unclear.

**Revisit a gap.** A policy can request another search with a specific missing
connection, alternative wording or discriminator found in a permitted message.
Track attempted subqueries and candidate versions. Stop on no new evidence,
a repeated query, a hard limit or completion under the declared policy.
A search with no hits may use `no_match` only after full eligible lexical
coverage and completion of the declared search, with degradation visible.
It means the search produced no match. It cannot prove that an event never
happened. On unresolved support with some evidence, report limitations.
An incomplete scan, unresolved authority or timed-out mandatory work returns
unavailable. No silent truncation or budget reset on a retry.

A trial can compare fixed, parameterized SQL score and predicate operations
over previously authorized IDs inside this closure. Bind parameters and
checked local scores to the exact query, source version and model. An absent
or invalid score is unavailable, never zero. No model-generated SQL, network
function, arbitrary table access or predicate that can undo a filter. The
earlier cached SQL experiment was another use of the same pointwise scores.

## Three open policy decisions

| Decision left open | Competing hypotheses | Discriminating comparison |
| --- | --- | --- |
| How much context should reach the reader? | A small constant budget reduces distraction. A question-dependent budget can retain necessary chains. | Freeze candidate order and reader. Sweep paired byte and token budgets and compare fixed with adaptive sizing. Measure complete support, grounded answers, distraction, abstention, latency and cost by number of required sources. |
| Which messages belong together in the final selection? | Pointwise relevance may suffice. Group selection may protect bridges, corrections and counterevidence. | Freeze the same expanded pool, reader and output budget. Compare pointwise, diversity and dependency-aware selection. Count questions that gain and lose complete sets, unsupported answers and unnecessary context. |
| How do we recognize an evidence gap and retrieve what is missing? | A low score or count may signal a miss. Explicit unmet dependencies or a focused second query may work better. | Freeze the initial packet, limits and reader. Compare no retry, score threshold and gap-directed retry. Separate sources already in the pool from those requiring new retrieval. Count caught and missed gaps, false triggers, added proof, regressions and incremental cost. |

For each, register the competing policies, paired examples, acceptance
criteria and cost limits before seeing held-out answers. Evaluate transfer
on unseen businesses, multilingual conversations, longer histories and
negative controls. Require reproducible improvement in fully supported
answers within the declared limits, with no access or evidence violation.
Report regressions and uncertainty by cohort. A tradeoff or an inconclusive
comparison leaves the decision open. No selected default, automatic fallback
to a pilot value, or implicit authorization to ship follows from these results.

## Answering and acting

The memory plane stops at the protected evidence handoff. For a controlled
reader comparison, use the identical packet, original question and clock
across readers. The optional reader returns candidate assertions, cited
source IDs and exact original UTF-8 byte ranges (start inclusive, end exclusive),
unresolved questions and proposed next steps. Reject unknown IDs, broken
character boundaries, mismatched quotes, missing support and citations to
data outside the packet. A valid quote still requires checking attribution,
meaning, revision, polarity, applicable scope and counterevidence. Separate a
reported claim from corroboration and from authority to act. Contradictory
reports can both be cited. A ranking score cannot break the tie.

Use deterministic arithmetic over validated time inputs for elapsed time,
before/after and due status. Preserve ambiguity and reject invented zones.
Any positive conclusion depending on a known missing qualifier stays
unresolved. Reader failure leaves retrieval measurable. Record it separately
and never persist generated interpretations through this read. This design
does not introduce a generative service in the memory plane.

A future hosted reader needs an independently authorized egress decision for
each source and recipient, [prompt contracts](prompt_contracts.md), recursive
sanitization before rendering or tracing, strict transport and schema checks,
domain and provenance validation, and separate commit policy. A local read
grant alone is insufficient. The recorded model comparisons are offline
evidence from synthetic inputs.

## Limits, diagnostics and rollout

Before enabling a trial, require one immutable, fully populated owner profile.
Bind the three policy choices explicitly per experiment. Validate positive
finite limits for query bytes, eligible rows and bytes, lexical work, index
space, model inputs, candidates, links, group size, response messages, UTF-8
bytes, reader tokens, elapsed time and concurrent requests. Allow zero for
optional work such as extra calls, rewrites, hops and follow-up rounds. Pin
analyzers, embeddings, score and selection implementations and versions.
Require deterministic tie handling and a tokenizer for the declared token
budget. Unknown policy, invalid combination or missing required dependency
disables the trial. Local lexical-only is an explicit valid configuration.

Use the lower of host and trial ceilings. The initial binding cannot exceed
the native scan ceiling of 256 receipt candidates or one MiB transport
envelope. Preserve the managed two-second assembly and release ceiling even
for the operator path. Its effective deadline is the earlier of the profile
deadline and that ceiling. Include checks and handoff. Larger histories and
slower model arms belong only to separately timed direct comparisons.
Count actual serialized request and response bytes, including IDs,
escaping, limitations and links, and reserve space for the complete frame.
Count original prompts and reserved output against any reader limit. Reject
oversized inputs before scanning. Use one monotonic deadline through release.
Bound CPU, memory, database time and work queues. Reserve time for lexical
fallback and release. A shared cap counts every attempt, including failures,
across all branches and workers. Exceeding optional bounds produces explicit
omissions when a safe answer remains. Otherwise return unavailable. There is
no operator SLA implied by a cached benchmark.

Collect access-controlled, aggregate diagnostics for eligible coverage,
channel readiness, stale generations, candidate and group counts, expansion
and pruning, retry outcomes, dropped evidence, abstentions, failure reasons,
cleanup, total attempts, token use, bytes and stage latency. Keep source
text, embeddings, queries, identities, raw digests and protected metadata out
of routine telemetry. Do not expose denied-row counts. Disable the trial
on an authorization failure that released data, loss of isolation, failed
cleanup or evidence corruption. Investigate before re-enabling.

Roll out the native deterministic path behind explicit owner enrollment.
Keep synthetic comparison channels isolated. Check restart, simultaneous mutation and backend loss
before a real trial. Disable by withdrawing the profile, invalidating permits,
canceling work and purging disposable state. Old clients and disabled or
older roots continue using their existing interfaces. Unsupported search
requests fail explicitly. No dual writes, schema rewrite, historical replay
change or mixed-version fallback. A production rollout, persistent search
index and broader host enrollment need separate approval and evidence.

## How to judge the architecture

| Stage | Measure independently | Failure signal |
| --- | --- | --- |
| Admission and retention | Exact readable versions per eligible delivery after restart and replay, even with extraction offline | Missing eligible text, duplicate occurrence, unauthorized or uncommitted text |
| Candidate generation | Per-channel and union recall, approximation loss, complete evidence paths and lexical coverage at the cut | A required record absent from the candidate pool |
| Expansion and selection | Precision and recall at the same limits, complete alternatives before and after pruning, dropped bridges and contradictions | The pool had an accepted path and the packet lost every accepted path |
| Follow-up | Trigger accuracy, new evidence, useful recoveries, harmful changes and extra work | A retry spends the budget rescoring identical inputs or displaces a complete path |
| Reader | Answer quality conditional on complete evidence, correctness with all citations, attribution, abstention, unsupported additions and elapsed-time errors | Error with sufficient visible evidence, or a plausible answer unsupported by its citations |
| Operations | End-to-end and per-stage latency distributions, cold and warm work, bytes, model attempts, tokens, cost and availability | Hidden retries, exceeded ceilings, leaked data or silent degradation |

Freeze the histories, forks, recorded cuts, questions, policies and resource
budgets. Run through direct classes with the same readable source population.
Seal candidate lists, reasons, final packets and reader outputs before scoring.
Only the evaluator can access accepted alternative proof sets. Before a
held-out run an independent reviewer must see each proposed supporting set
rendered exactly as the reader will see it, with the question and clock,
without access to hidden identities, labels, wider history or model replies.
Check each alternative in each branch, the negative controls, unanswerable
cases and any change to rendering. Check implicit identity, direction,
time, missing pointers and contradictions. Pair verified, anonymous and
wrong signers. Only visible verified identity can establish the named signer.
Separate disputed labels or insufficient visible proof from retrieval loss
and reader error. Retain such cells and original scores in the audit. Resolve
or mark them indeterminate before comparing policies. Report their counts
and denominators explicitly. Never change labels after seeing answers.
Keep a
required-evidence reader control in a separate evaluation pass. Score negative
questions for abstention and false claims. Inspect actual responses and grade
changes. Preserve failed cells, distinguish reuse from fresh calls and disclose
missing evidence. Retrieval success, reasoning success, proactive attention
and host-level success are distinct claims. No result here certifies the
latter two.
