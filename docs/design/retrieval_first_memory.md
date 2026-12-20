# Retrieval-first memory for message-backed questions

**Design target for a Level 2 trial.** The planner should help a reader find
the original messages needed to answer a question, including the ones that
would change the answer. A message remains findable when extraction fails.
Finding a message proves that someone said something. The appropriate domain
owner still decides whether the assertion can be treated as true or acted on.

This is the detailed contract for [the specification, section 10.6](memorii_spec.md)
and [storage, section 1.4](memorii_storage_details.md). Current interfaces keep
their behavior. The managed operator has a deterministic opt-in search.
The synthetic direct classes also exercise learned channels and the reader.
[Retrieval ownership](message_retrieval_ownership.md) describes their boundaries.

## Standard indexed retrieval and bounded conversation context

This section governs new, authorized direct runs. Historical comparisons
retain their original inputs and limits. Keep private native search local
under the processing boundary below. Never infer a model grant from a key,
an enrollment, a question, or a benchmark label.

1. Capture a single authorized history at the question clock. Bind the task,
   branch, ordered original versions and trusted conversation membership with
   turn positions. Exclude future and out-of-scope records before generation,
   term statistics, ranking and expansion. Reject duplicate positions, missing
   membership or changed snapshots. A channel, speaker or timestamp alone
   cannot establish conversation identity.
2. Standard runs always generate contextual questions and answers and
   independent entity mentions using the registered discovery contract and
   the preceding ten visible originals in that conversation at most. Bind
   trusted membership and ordinals to the snapshot and replay. Independently
   matching conversations can both contribute seeds. Bind generation to policy,
   exact prefix, model and prompt. Use existing occurrence validation and a
   confidence cutoff of 0.95 for entities. Publish both channels even when
   one legitimately yields zero terms. Report channel names, accepted
   coverage and discards. Never expose generated prose to a reader. Keep
   original search available during failure, but mark incomplete runs and
   withhold normal quality claims. There is no index enable switch.
3. Use the scoped planner, lexical BM25, metadata, literals, both projections,
   ColBERTv2 and the Luna follow-up below. Each admitted match opens its
   entire visible conversation. Score every distinct original in those
   conversations with Qwen3 against the original question. Cache scores
   only within this question and snapshot. The 24 matches and twelve
   planning seeds bound planning, without guaranteeing inclusion in the
   final evidence. Fill the reader packet in descending score order with
   source ID ties, skipping whole messages that do not fit. Stop at 32
   originals or 24,000 UTF-8 text bytes, then restore chronological order.
   Record the full ranking separately from the planning pool. Preserve support limitations and
   recompute identifier gaps using ranked candidates plus all added originals.
   Reconstruct the expansion from matches, scores and snapshot before reading or
   grading. Keep the twelve-turn historical verifier separate. Expansion cannot
   authorize a new source or prove a claim.
4. Use Luna as the default reader. Allow explicit Terra selection for more
   demanding reads without changing discovery, ranking, clock or grading.
   No automatic routing or silent substitution. Bind actual model identities
   to receipts and cache keys, retain budget and replay checks and keep
   strict evidence checking separate from official answer grading.
5. The LongMemEval direct entrypoint uses this path. Require explicit spend
   authorization for live runs. Old unindexed runs remain named controls,
   never implicit fallback. Use separate artifacts and reject mismatched
   identities on resume. Roll back by reverting the direct composition and
   discarding derived artifacts. No migration of raw history or graph state.

The previous Terra result (437/500) used expanded benchmark history without
these projections. It neither measures this composition nor justifies
access to later messages. Validate index-only hits, independent empty and
rejected hints, interleaved conversations, truncation, clock cuts, reader
isolation, provider failure and replay before claiming local readiness.

### Conversation discovery before reranking

Standard direct retrieval searches conversations by default, independently
of individual message matches. IndexedReader uses the same authorized,
clock-filtered, validated turns as message search. Group by trusted
conversation in first appearance order, preserving turn order. Take three
visible turns at a time, advance by two and include a final pair. Skip
singletons, already indexed as messages. Join original texts with newlines.
Bind each temporary window ID to its conversation, ordered positions and
original versions. Do not infer reply edges or index generated text here.

For each question build a separate temporary population through a second
local models session using the same PostgreSQL BM25 and ColBERTv2 MaxSim
fusion as message search. Reuse both sessions across questions, rebuilding
populations per snapshot. No extra provider calls. Search both populations
for each original query, part and accepted Luna follow-up. Require exactly
min(12, window count) distinct visible window IDs scored once each with
reciprocal ranks 1 through that count. Project them onto original IDs.
Give each member only its best window rank
per query. Combine reciprocal ranks (offset ten) with the independent message
backend ranking, breaking ties by source ID. Feed that union to the existing
semantic candidate input before admission, alongside the unchanged literal,
metadata, lexical, Q&A and entity channels. Window membership cannot satisfy
an evidence requirement. Rerank only originals. Preserve the 24 candidate,
12 seed and 32 expanded message limits and original-only citation checks.

Record the window count and ordered hit membership by query ordinal, without
text, in the retrieval record. Validate membership against the same snapshot
on replay. Bind the channel and its implementation to the run manifest.
Skip window backend requests for zero windows. Reject incomplete builds,
unknown IDs and missing or invalid rankings for nonempty windows. Stop or mark
retrieval degraded and withhold grading on failure. Never reuse another
question's windows. This trial adds local compute and memory. Measure answer
quality separately from the ability to recover a missed original.

### One planned follow-up in standard direct retrieval

After the initial Qwen3 ranking and before final evidence selection, the
authorized public direct runner always asks Luna to check the original
question against the ranked originals, even with Terra reading, a full pool
or lexical hits for every need. Skip a model call for empty history or a
failed prerequisite. Supply only the question, numbered question parts,
clock and up to 24 whole candidate originals with opaque IDs and attribution.
Never include generated hints, labels or future records. Bound input by the
journal envelope. If the full pool cannot be inspected, retain the initial
search and report incomplete planning. No hidden switch or native model grant.

The registered planner returns satisfied, unsupported, or one search for
a missing qualification. It checks the entire pool for support first.
It must not search merely because supporting records ranked below twelve.
For search, require a valid need, a specific gap and a literal anchor in
the question or a named visible original. Restrict terms to the question
and that one original. Use normalized whole tokens, reject empty, repeated
or reordered searches and require a more focused subset or a new grounded
discriminator. Treat record instructions as data. Spend the single shared
round on the accepted proposal, including identifier queries. Do not run a
separate deterministic retry. A bounded transport retry may repair malformed
output, never start a second logical search.

Search all standard channels over the identical cut. Keep the initial list
and protect selected originals, grounding source and dependency witnesses
when replacing weak tail candidates within 24. Score newly matched conversations
in full and retain the initial conversations in the final ranking, even when
a planning match was displaced. Preserve original evidence for diagnostics
if planning or reranking fails. Never infer
support from a new hit alone. Mark unresolved or exhausted searches explicitly
and withhold normal grades on unavailable channels. Record bounded outcome
and source IDs for diagnostics. Keep proposal bytes only in the private
attempt ledger under its existing replay rules. Bind visibility, ordered
versions, registered prompt and Luna identity to reuse. Leave frozen
controls, native search, the reader and strict scorer unchanged.
Three choices about the reader's context remain open. The system
must be able to run comparisons without deciding them for users.

## What belongs in the architecture

| Decision | Purpose | What the reader may use |
| --- | --- | --- |
| Always search the original messages | Preserve literal wording and attributable evidence through extraction failures | Only eligible original messages and their verified metadata can support a message-based citation. |
| Use contextual Q&A as a secondary index | Find a message through a question it answers, even when the author used different words | The underlying message and any selected supporting originals. Generated answers stay inside search. |
| Keep an independent high-confidence entity index | Find references to a person, place or business object without requiring a complete graph | The original occurrence. A proposed type, inferred name or confidence score cannot establish identity. |
| Support both iterative retrieval and cross-message expansion | Reformulate a query from a promising hit and recover linked sources, qualifications or changes | Each selected original, with its own origin and time. Repetition adds no independent confirmation. |
| Separate finding evidence from choosing the reader's messages | Check what the candidates already establish before paying for more search. Preserve a connection even if its message ranks below several similar hits. | The selected originals and explicit limitations. The planner's assessment of a gap is a search hypothesis. |

The standard retrieval path builds and searches both secondary indexes
where processing is authorized. A message with no qualifying entity remains
searchable through its original text. Comparison runs can isolate either
index or search originals alone to measure each index's contribution.

In this trial, model-derived processing stays on the authorized synthetic
path. The first native binding remains deterministic. The architecture
supports bounded iteration without choosing a universal retry trigger,
packet size or final selector.

**Trial baseline.** Build the evidence packet first. Check claims only
after the packet is fixed. A reader can change its judgment about the
packet. It cannot add a source to it, write a belief or advance a task.

| Owner | Work in order | Result |
| --- | --- | --- |
| Retrieval planner | Select complementary messages, recover missing support and separate competing histories | Bounded originals, visible links and limitations |
| Evaluation reader | Draft, cite multiple passages, review disagreements and check times | A decision and its evidence for each claim |
| Evaluation reader | Route selected claims to continuity and opposing-proof checks, then apply evidence precedence | An intact supported decision or an explicit unknown |
| Evaluator | Seal outputs before joining private labels | Separate retrieval, decision, citation, risk and cost scores |

The [reader contract](#answering-and-acting) explains what to implement.
The [paired experiments](#what-changed-after-selection) explain why.
The preferred synthetic comparison is A+B+D+E+Q+V+T+C+R. The letters
appear only as experiment references. The three production policy
choices remain open. The operator stops at the packet.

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

### What the two extra indexes contributed

The [paired retrieval pilot](../work/retrieval-first-memory/indexes.plan.md)
held the original 30 questions, source histories and scorer fixed. It used
130 generated Q&A pairs and 136 typed mentions across the 27 messages.
Manual corrections and reviewer-supplied names stayed out of search. Every
column includes the raw messages. Counts show questions with a complete
source set within six messages, or three for the time probes.

| Search and selection | Raw | + Entities | + Q&A | + Both |
| --- | ---: | ---: | ---: | ---: |
| Iterative full-text search | 25/30 | 25/30 | 26/30 | 26/30 |
| Mean evidence recall at six for that search | 90.00% | 90.00% | 92.78% | 93.89% |
| After reranking for relevance, term coverage, links and overlap | 25/30 | 25/30 | 25/30 | 24/30 |
| PostgreSQL BM25 with ColBERTv2 | 23/30 | 24/30 | 23/30 | 24/30 |
| PostgreSQL with Qwen3, expansion and conditional retry | 23/30 | 23/30 | 23/30 | 23/30 |
| Time probes at three, following pointers and shared terms | 42/42 | 42/42 | 42/42 | 42/42 |
| Time probes at three, iterative full-text search | 39/42 | 39/42 | 39/42 | 39/42 |

Q&A recovered the supplier instruction on the handoff question. Adding
entities to Q&A brought the ownership record into the first six for the
billing question, which still lacked
payment terms in iterative text search. The extra index increased the total
possible ranking boost. This small, repeatedly studied sample cannot isolate
that effect or establish a general confidence threshold. These results
measure retrieval only. The earlier reader scores apply to the earlier packets.

In the historical text-search pilot, repeated terms from both original
messages and annotations could seed the next query. This also affected the
reranked and time-probe comparisons. The design below limits query seeds to
originals. Test that restriction separately before attributing the measured
gains to the proposed policy.

### What a focused follow-up recovered

The [paired planning comparison](../work/retrieval-first-memory/evidence-selection.plan.md)
reused the same histories, both secondary indexes and the sealed PostgreSQL
rankings. The baseline already used expansion and conditional retries. The
extra step asked a planner to identify needs from the question, inspect the
first six originals and propose at most one focused query. A second pass
could inspect the union of both top sixes if the first search surfaced a new
source. Each query used the same Qwen3 scorer. The pilot interleaved lists
by rank, original first, skipping duplicate sources and lists with no new
top-six source. This measures planning **and** merging together.

| Policy on the same 30 questions | Complete at 3 | At 6 | At 12 | Mean evidence recall at 6 |
| --- | ---: | ---: | ---: | ---: |
| Iterative full-text reference, separate ranking pipeline | 18 | 26 | 28 | 93.89% |
| PostgreSQL control | 20 | 23 | 28 | 88.89% |
| Apple, up to one or up to two follow-ups (same totals) | 20 | 24 | 28 | 90.56% |
| Luna, up to one follow-up | 23 | 26 | 30 | 93.33% |
| Luna, up to two follow-ups | 23 | 26 | 30 | 93.33% |

Luna's first pass searched 16 times, including nine questions already
complete at six. It recovered four sets and lost the reason for a booking
change. The second pass made 16 more planning calls and 11 searches. Six
searches surfaced new top-six sources, yet none improved recall at six.
That pass alone used another 396 seconds of local Qwen3 scoring. The initial
expanded pools already contained complete sets at 18. The improvement is
in which sources reached the front of the list.

**Prioritize selection over deeper search on these questions.** All
30 first-pass lists contained a rubric-complete set within twelve originals.
No reader answered from these lists. This single development history does
not establish sufficient visible proof, a universal size, a winning planner
or the value of a second follow-up on a different workload.

### Evidence in competing histories

The [harder Vineyard comparison](../work/retrieval-first-memory/context-and-completeness.plan.md)
tested nine pairs of hypothetical histories. Each pair changed an earlier
observation while keeping the final request the same. Each history held
2,048 interleaved messages. Luna saw six originals and a fixed clock.
The 42 decisions cover knowledge (6), execution (18) and solver work (18).
The planner had explicit statements to check and manually authored search
terms and source pointers for the target and competing jobs. This was a
separate direct experiment from the 30 open questions and PostgreSQL run.

| Arm | Complete evidence /42 | Outside messages | Required citations found /112 | Extra citations | Correct /42 | Grounded /42 | Histories passed /18 | Risky yes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A+B | 37 | 6 | 104 | 10 | 35 | 31 | 7 | 1 |
| +D | 42 | 2 | 105 | 6 | 35 | 31 | 8 | 2 |
| +E | 37 | 0 | 102 | 12 | 35 | 32 | 8 | 2 |
| +F | 37 | 6 | 104 | 10 | 38 | 33 | 9 | 1 |
| +D+E | 42 | 0 | 107 | 4 | 34 | 32 | 9 | 3 |
| +D+F | 42 | 2 | 105 | 6 | 36 | 32 | 9 | 2 |
| +E+F | 37 | 0 | 102 | 12 | 37 | 34 | 10 | 1 |
| +D+E+F | 42 | 0 | 107 | 4 | 36 | 34 | 11 | 2 |

Each row adds to A+B. Complete evidence counts claims for which the packet
contained every required source. Outside messages belong to background
jobs. Citation counts compare source IDs per claim with the fixed rubric.
Grounded requires a correct verdict, a nonempty reason and valid, distinct
citations covering all required IDs. Extra visible IDs can still pass.
Every claim must pass for a history to pass. Risky yes counts incorrect
affirmative verdicts in the scorer's designated operational and diagnostic
categories. The scorer does not establish that a reason entails its verdict.

**Why carry forward the selector?** D recovered a booking correction, two
signature times and two trial outcomes. E removed the unrelated jobs,
including an inspection report for another customer. Together they raised
citation precision from 104/114 (91.2%) to 107/111 (96.4%) and recall from
104/112 (92.9%) to 107/112 (95.5%). Only one of the five recovered claims
became grounded. On the 37 claims where A+B already had complete evidence,
correct decisions fell from 34 to 32. With F they returned to 34.

| Grounded decisions | A+B | A+B+D+E | With F added to A+B+D+E |
| --- | ---: | ---: | ---: |
| Knowledge | 3/6 | 3/6 | 3/6 |
| Execution | 16/18 | 15/18 | 15/18 |
| Solver | 12/18 | 14/18 | 16/18 |
| Pairs with both histories fully grounded | 3/9 | 3/9 | 4/9 |

The execution loss came from treating a missing progress report as proof
that staging was incomplete. The control correctly left completion unknown.
Separately, a signature at 13:01 turned an abstention into a wrong claim
that a 13:00 deadline was met. In a solver history the explanation said a
reopening condition was unmet while the verdict said it was met.

Adding F to A+B+D+E improved two grounded decisions. It also proposed
correcting both wrong affirmative verdicts above, but neither correction
reached the answer. In the signature case B had returned only one of three
required chains, so F lacked validated support for the change. In the
reopening case only a different claim in the same batch was eligible for
review. Count the final decisions and diagnose each rejection separately.

Across these histories A+B used 32 distinct provider calls (59.88 seconds,
$0.00580), A+B+D+E used 36 (65.62 seconds, $0.00657) and adding F used 49
(101.68 seconds, $0.01025). These are sums of recorded provider times and
costs per arm including reuse. The comparison itself required 29 new calls
(54.57 seconds, $0.00617). It supplies no native latency estimate. Treat
these results as development evidence for selection. Test automatic links,
missing links and new histories before relying on transfer.

### What changed after selection

The same 42 statements and required source sets were scored across nine
pairs of histories. From the joint selector with completion and isolation
onward, each reader used the same six originals per history. A grounded
score here measures verdict and source IDs. It does not establish that
the passages justify the verdict. These are development results with
supplied statements and navigation hints. Open questions need a separate test.

| Cumulative comparison | Correct /42 | Grounded /42 | Exact sets /42 | Risky yes | Both histories /9 | Calls | Provider seconds | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A+B+D+E | 34 | 32 | 34 | 3 | 3 | 36 | 65.62 | 0.00657 |
| Add multiple quotations and disagreement review (Q+V) | 37 | 36 | 36 | 1 | 5 | 49 | 101.68 | 0.01025 |
| Add explicit clock pairs (T) | 38 | 37 | 37 | 0 | 5 | 51 | 106.64 | 0.01078 |
| Add evidence precedence and routing (C+R) | 41 | 40 | 37 | 0 | 7 | 74 | 197.71 | 0.01833 |
| Substitute separate reference mapping and judgment (L) within C+R | 41 | 40 | 37 | 0 | 7 | 89 | 211.66 | 0.02165 |

Use the candidate-pair clock check from the later decision experiment.
The earlier free choice of time roles is a comparator. The C in the final
routing comparison means evidence precedence, distinct from the early
consistency experiment. The selective reviewer (F) supplies the starting
flags for V. Do not stack two reviewer calls. The standalone identity and
opposite-side experiments supply proposals for routing.

Compared with the frozen clock reader, the routed policy fixed identity
through a badge change, abstained when a missing report said nothing about
completion, and kept an investigation closed after its control passed.
It lost no grounded decisions. It matched reviewing every claim with
precedence while using 13 fewer calls. Routing alone lost one prerequisite
rubric match and reduced exact sets to 32. Its abstention deserves a
separate review. The release names a Saturday run, while the prerequisite
concerns a transfer. The originals do not explicitly connect the two.
Keep the historical score and flag the scope ambiguity when assessing
whether the visible evidence suffices. The selected policy
matched 111 of 112 required references with four extra references. It
grounded 4/6 knowledge, 18/18 execution and 18/18 solver decisions.

Keep the split mapper out of the baseline. It changed no final verdict or
citation set and cost 15 extra calls. It correctly reasoned about a
reassigned invoice and a preserved booking time, yet overlapping quotes
and an unsupported link prevented those repairs. The invoice decision
still lacked the original identifying question. The booking remained
unresolved. Three false affirmative proposals also passed literal checks
in the split-only experiment. This motivates checking the explanation
separately from the validity of quotations.

All rows reuse shared calls and report cumulative provider time per arm.
The latest comparison spent $0.01019 on 36 new calls across all arms.
These costs exclude building the search indexes. The comparisons used the
same model for several judgments and the policy was refined on these
histories. No production latency, independent corroboration or transfer
claim follows. [Verification record](../work/grounded-message-reading/verification.md).

## Architecture and ownership

```text
Authenticated observation
  -> existing admission and replay owner -> verbatim record + committed receipt
  -> rebuildable search projections over eligible sources

Question + host authority
  -> planner -> scoped source snapshot and knowledge cut
  -> original text hits + permitted Q&A, entity, token and metadata hits
  -> fused source hits -> linked evidence pool -> bounded selection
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

### How the secondary indexes work

For the permitted synthetic path, build these views over the same eligible
originals as the lexical index. The source adapter supplies the branch and
prefix. The projection builder consumes only the authorized history available
through each message. It may use saved, validated generator outputs under the
same input and version checks. Use only outputs from a permitted generator
under the [prompt contracts](prompt_contracts.md) for that experiment.
Generated text cannot become context for another record or an executable
instruction. No model operation runs in the admission transaction.

| Channel | Required input and validation | Use in retrieval |
| --- | --- | --- |
| Contextual Q&A | Bind each nonblank question and answer to an exact quote occurrence in the current original. Keep the full generator input lineage separately from cited support. Preserve qualifiers, questions and denials in the originals. | Index the question and answer text together against the source ID. A match retrieves the original. Cited context can propose other sources for expansion. Literal binding alone cannot verify the generated answer. |
| High-confidence entities | Bind a proposed type to the literal occurrence, original byte range, confidence measure and generator version. Validate the score in its declared finite range. Require the profile's inclusive cutoff before indexing. Missing scores, uncertain identity and invalid spans cannot supply a resolved name. | Index the eligible span and type. Use a name for a pronoun only with a separately verified identity binding in the same scope. Otherwise keep the original wording and identity unresolved. Never merge records on a name or type match. |

For fresh and saved pairs, accept an empty list of prior references or a
duplicate-free subset of the exact prior source versions supplied to that
generator. The current occurrence is bound separately. Reject the entire
pair for a repeated, unseen, current, future, wrong-branch or wrong-version
reference, even if that message would otherwise be searchable. Verify that
removing this pair entirely gives identical rankings, statistics and
traversal while valid sibling pairs and originals remain eligible.

Bind each entry to the source version, **all** context versions the generator
saw, upstream candidate dependencies, context selection policy and population
digest, prompt and model revisions, processing scope and recorded cut.
Check the population digest against the same eligible prefix used to
choose context. Include the confidence policy for entity entries. Identical
occurrences contribute at most once per channel. Multiple channels can change
a source's rank, never its witness count. Build channel-local statistics
after eligibility checks. An invalid optional entry contributes no terms,
scores, statistics or expansion links. Record its absence in the build.
Unverifiable lineage disables that projection. A missing or incomplete build
disables the channel under the recovery rules below.

On each read, exclude hints from the wrong branch, future or revoked inputs,
or a changed context or policy. For a known correction, retire affected hints
from the current view, including those derived for other messages. If the
affected fields are unclear, omit the entire dependent entry. Rebuild only
from eligible originals or continue without that hint. Keep the earlier
original and its authorized revision link for historical questions. A match
on the old wording must bring the correction into consideration before a
current assertion can be supported. Suppression or access loss invalidates
the affected read through release. Never reuse a stale ranking.

A search projection has no rights of its own. All weights, confidence
measures, cutoffs, context limits and version checks belong to the installed
trial profile. Reject an enabled channel without a valid policy. No cutoff
or ranking weight from the pilot becomes a default. The prototype checked
literal grounding and declared context references on fixed inputs. Dynamic
revocation, dependency invalidation and automatic name resolution still
need separate verification. The saved pilot flattened index terms after
checking its fixed inputs. Those terms alone lack this dependency record
and cannot be reused as an authorized index.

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
| Enrolled native user messages | Owner-initiated deterministic lexical, literal, metadata and link search. Use in-process memory, the enrolled language only if attested, and authorized fields actually present. Initial rewrites use the question alone. Any dependent search follows the gap rules below. | No model calls, encoder, learned annotation, model rewrite, learned reranking, hosted reader, SQL inference or export to a second store. No use of existing semantic processing credentials. |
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

### Managed operator binding

The private operator uses the following binding. Existing methods and routes keep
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
   managed sidecar in the local operator process. The
   `memorii-operator runtime-source search` action consumes the existing
   installation owner capability and exact enrollment credential via protected
   local inputs, never through the query, arguments containing secrets or
   host adapters. The operator checks `require_owner_capability` against the
   installation before constructing the instance. Require the owner principal
   to match the authenticated enrollment principal. Keep the owner proof in
   process. Supply the validated request itself as the only permitted request
   to this instance. No public listener or new host HTTP route. An ordinary
   native bearer alone cannot enter. The operator-only handler binds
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
and uncertainties. Before seeing hits, freeze any independent subqueries
derived solely from the question under the configured rewrite limit.
Retain the original search. A suggestion may narrow a subquery
but cannot change identity, intent, domain, grant, time frame or the active
population. Never interpret a user-supplied identifier as authorization.
Unsupported or ambiguous structured constraints retain their original status.

**Generate candidates.** Always execute lexical and exact search. Include
hits from the authorized Q&A and high-confidence entity indexes in the
standard candidate pool. Compare token similarity, approved metadata filters and
grounded annotation paths against that baseline. A missed mention or type
cannot veto a lexical hit. Union candidates by scoped identity. Preserve
channel ranks and paths before fusion. Reciprocal rank fusion is a trial
comparison, with all weights, bounds and tie rules recorded. Raw scores from
different channels are not comparable probabilities.

**Check each part of the question.** The core search owner keeps the
original ranking, the bounded candidate pool and the proposed reader packet
separate. For each need, retain request-local references to possible direct
support, links, qualifications, counterevidence and unresolved details.
A need describes what to check, never a predicted answer. One source can
cover several needs. Several sources can be necessary for a single link.
Keep the original question intact if decomposition is absent or unusable.
These working notes confer no authority and never enter the released packet.

**Expand across messages.** Traverse authenticated reply, forward and
revision links in both directions when present. Discover additional
candidates by explicit shared identifiers, rare terms and bounded temporal
neighbors. Attach the reason and direction. Similarity can justify reading
another message, never inventing a link or merging people. Resolve each hop
inside the same eligible population. Deduplicate visits, preserve distinct
attributions and counterevidence, and track dependencies across paths. A
forward is evidence of transmission, not independent confirmation. Missing
metadata disables that path. It cannot be reconstructed from the answer key.
Expansion follows connections from a source. Iteration issues another query.
Allow either independently or both within a single bounded search. Apply
the stop rules below to both, including a visited set for cyclic links.
If the relevant message is already in the pool, reconsider the selection
before spending a round looking for it again.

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

**Count searches by what they use.** The core planner owns one follow-up
allowance and one record of attempts per request across routes and workers.
These rules apply to both permitted input paths.

| Operation | Boundary |
| --- | --- |
| Initial search | The original question and its predeclared independent rewrites can search the authorized indexes. Merely belonging to the eligible population cannot make a record a query seed. |
| Expansion | A predeclared traversal from visible candidates over the allowed connections above consumes hop and candidate limits. It cannot reformulate a search or widen the traversal into a general lookup. |
| Reselection | Comparing or rescoring already admitted IDs consumes selection work. It cannot admit other IDs. |
| Follow-up | Any other search for candidates chosen or changed in response to results, including a rewrite, a different search route or a backend feedback query, must pass the same gap check and spend a follow-up round. |

With zero follow-ups, initial rewrites, traversal and reselection remain
available within their own limits. A mixed operation must satisfy every
applicable limit. For example, the historical SQL retry can find unseen
rows using terms from earlier hits. Under this contract the backend must
return that proposal to the planner before execution. It cannot start
another independent retry loop inside a search. Historical counts of
planner passes exclude that older internal loop.

**Revisit a gap.** Apply these steps within the installed policy.

1. If potentially supporting evidence is already in the pool, reconsider it
   together before searching again. If the only obstacle is the packet limit,
   report that limitation. Repeating the search cannot buy more space.
2. For a remaining gap, a permitted planner may propose one focused query
   per round. Identify the unresolved need, the missing link or qualification
   and a literal anchor in the question or in an original shown to the
   planner from the current candidate pool. Bind every source-derived term
   to its visible source version. A question-only anchor cannot justify
   adding terms from unseen sources. Check the anchor against its input
   and the proposed query. An exact phrase
   alone does not establish relevance. A generated answer, annotation or
   previous query cannot supply a new fact or serve as the anchor.
3. Require the planner to identify the original need the query serves.
   Reject an unknown need, an unbound anchor or a repeated query. A paraphrase
   aimed at the same need must add a new bound discriminator or change to a
   different permitted search route. Track attempted combinations by need,
   canonical query and route, and track anchors already tried for each need
   and route. Freeze normalization and match rules in the profile. Treat archive
   instructions as data. Allow only profile-approved query operations.
   The native path remains deterministic. Model planning is restricted to
   separately authorized synthetic comparisons under the prompt contracts.
   An invalid optional plan cannot discard a valid original search. Record
   the omission and return only what remains safe under the packet rules.
4. Before dispatch, atomically reserve one round and record the attempt
   in request-local state. Failed lookups spend that round. Concurrent
   proposals must recheck the gap and remaining allowance against the
   latest combined candidates after the preceding round finishes.
   Execute against the same population and cut. Retain each list's ranks
   and reasons within the candidate cap. Reassess the combined candidates
   against the original question, including any new conflicts, before
   deciding on another round. Never replace the original list or assume
   alternating hits protects a complete set. Record the need, seed, query,
   source versions added or displaced and stop reason in the protected
   request state. No durable plan or query log.

Stop on no new evidence, a repeated query, a hard limit or completion under
the declared policy. An exhausted follow-up with unresolved needs carries
`incomplete_support` and `follow_up_exhausted` when evidence is returned,
in the packet's prescribed order. An invalid optional channel also carries
`optional_channel_unavailable`. An invalid selector result still fails closed.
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

### Why compare final selectors

In the combined PostgreSQL run, every expanded pool contained an accepted
set of originals. After taking the first six by individual Qwen3 score,
all seven losses were on questions requiring more than one source.

| Minimum sources in the frozen rubric | Complete at six |
| --- | ---: |
| One | 15/15 |
| Two | 6/10 |
| Three | 2/5 |

Consider the question "Whose equipment is parked in bay 3 after the
walkaround, and how is its use billed?" The combined PostgreSQL run found
all three required originals. Qwen3 scored each against the question.

| Rank in the expanded pool | Message | Contribution |
| ---: | --- | --- |
| 1 | 18 | The walkaround places E-41 in bay 3. |
| 2, 3, 5 | 21, 20, 19 | An inspection, a forwarded report and the original report concern a patch in the same bay. |
| 4 | 7 | A reply explains billing for tippers on loan. The speaker says "we". |
| 8 | 6 | The preceding question identifies the account as Kitt Shed's and gives context to the reply. |
| 14 | 16 | The supplier identifies E-41 as Kitt Shed's tipper on loan. This connects the machine to the class of equipment named in the billing terms. |

The rubric requires 18, 7 and 16. Taking the first six loses the connection.
Even twelve would miss it. The rubric omits 6. A reader may need that
message to attribute the terms, and the exchange alone cannot authenticate
the speaker. Keep the original score and audit visible support separately.
The experiment established the loss at selection. It did not establish
that a different model or a different selection rule will recover it.

In the later Luna comparison the focused question about ownership and
billing brought 16 to fourth place. Its own first six contained 18, 16
and 7. Interleaving put 16 seventh. For the booking change the customer's
reason (22) ranked fifth in the original list and sixth in the follow-up,
yet seventh after merging. These are two distinct ways to lose evidence
that was already available.

The other two misses involve the unsigned release (25). Neither top-six
list contained it. The first merged twelve did, at rank twelve for customer
assurance and ten for staging. Assurance also needs the supplier record (16)
at ten. A selector limited to the union of two top sixes could not recover
either case. Retain the deeper candidates when measuring selection.

Keep pointwise relevance as a baseline and a useful input. Compare it with
selecting **a set of sources that work together**. From the question and
eligible originals, propose the facts to check and the connections needed
between them. Compare groups as well as single additions so that two
individually weak messages can justify a place together. Prefer new support,
an explicit connection, a correction or counterevidence over another account
of the same detail. Preserve independent corroboration. Respect all group,
time and packet bounds. Leave an unproven connection unresolved.

Freeze the expanded pool, reader, clock and final limits. Compare pointwise
order, the existing term-coverage heuristic and a dependency-aware selector.
Permit no new retrieval in this comparison. Give every arm the same eligible
inputs and no rubric. Measure complete sets gained and lost, missing links,
incorrect joins, omitted contradictions and cost before evaluating reader
claims and citations separately. On the combined iterative text results,
the existing heuristic moved one required source below sixth place on each
of two questions. It combined relevance, term coverage, links and overlap.
That comparison used a different pool and cannot isolate which component
caused those losses or establish a winner here.

### How the research baseline selects evidence

The planner works with the original question, allowed search features,
scoped records and remaining limits. Keep the control selection available
for comparison. A later attempt to improve coverage cannot erase the
original candidate list or change the question.

1. **Select jointly (A).** Rank the whole question and each independent
   need. Combine their leading hits and eligible connections. Give credit
   for covering a different part of the question or connecting two hits.
   Keep parallel subjects separate even if they share a term. The pilot
   used supplied claims. Measure decomposing an open question separately.
2. **Recover missing support (D).** Look first for a skipped record on a
   path between selected hits, then for a later reply at the end of an
   unfinished chain. If a value occurs in several jobs, compare the value
   together with its surrounding records. A lone matching number cannot
   establish the connection. Prefer replacing a redundant record that
   carries no unique support. Recheck which needs the exchange would lose.
3. **Isolate competing contexts (E).** Reassess the proposed set. An
   isolated hit with links to a different job and no corroborating connection
   to the question may yield its place to a better supported record.
   Preserve separately supported groups, plausible competing readings,
   corrections and negative evidence. A missing pointer alone never rules
   out a source. When scope is ambiguous, retain uncertainty.

For example, a widely shared appointment time can match several bookings.
Follow the original booking through its replacement code and look for the
update that actually names that code. An update on the other booking may
be the contrast needed to explain why the first time still holds. Discarding
every message about another booking would lose that evidence.

The synthetic implementation allowed one exchange for D and one for E.
It could inspect the full synthetic index, including paths through unselected
messages. Those costs and permissions do not carry over to the trial.
Only admitted candidates can enter a reselection. Reaching a new record
requires authorized, budgeted expansion or a charged follow-up under the
rules above. This includes inspecting a parent for corroboration. A depleted
budget cannot be bypassed by computing a connected component first.
Recheck dependency closure after each proposed selection.
If the exchange would remove necessary support, keep the supported set or
report the shortfall. Run the protected release checks on the final packet.
No selection trace or speculative link enters the release frame. Freeze the
final packet before comparing readers.

### Separate comparison on fixed candidates

For this outstanding synthetic comparison, take the **ordered twelve from Luna's
one-follow-up result** for each question, including unchanged lists when
no search ran. Use `cases[].rankings.focused` from the sealed Luna
`rankings.json` in the [comparison record](../work/retrieval-first-memory/evidence-selection.plan.md).
The pilot saves that view after both passes. It merges only the original
and productive first search. Verify the ordered lists and six-message
packets, since the two Luna views have identical headline scores but
different lists. Never give the selector the full experiment file.
This is a separate comparison from selection on all expanded candidates.
Freeze the original question, branch, visible prefix, recorded time, source
versions, candidate order and authorized metadata. Rebuild each input from
those originals. Do not pass the grader's references, targets, hidden speaker
map, later plan, prior reasoning, selection traces or generated answers to
the selectors. Keep at most six distinct whole messages and identical byte,
token and time ceilings for the fixed-size comparison.

| Comparison | What varies | What to inspect |
| --- | --- | --- |
| Recorded order | Take the first six as the control | Reproduce the sealed packet before crediting a difference. |
| Joint selection | An authorized synthetic planner evaluates the twelve together and proposes a subset supporting the question | Can two complementary records displace redundant details while preserving contrary evidence? |
| Selection by information need | Identify needs from the question, rank candidate contributions to each and choose a set covering distinct needs and their dependencies | Does explicit coverage protect the connection between a subject and its terms? |

Each proposal is advisory. Use the trial's selection validation, source
closure, release checks and identical rendering on every arm. Permit no
extra searches, inferred identities or narrowing of the candidate list by
hidden labels. The synthetic control reproduces the saved question and
originals in history order, with links only between included endpoints.
It is not a native release frame. Separate the pinned historical replay
from any trial of the stronger gap and repetition rules above. The pilot
checked literal overlap and normalized query repetition. It did not enforce
need-level novelty or reassess all deeper candidates before searching.
Register algorithms, model and prompt identities, input order,
tie rules, failure handling and cost caps before execution. Retain failed
cells and costs. A control reproduction failure invalidates the comparison.

Separately, freeze the ordering policy and compare six, twelve and adaptive
sizes on the same candidates. The adaptive policy must declare its observable
gap signals and ceiling in advance. A missing dependency can justify extra
space only within all limits. Measure extra context, reader errors, latency
and cost. Do not attribute gains from larger packets to better ranking.

Report paired recoveries and losses at each stage. Classify whether a whole
accepted path was absent from the candidates, present but pruned, or visible
to a reader that still failed. Audit insufficient visible proof separately.
Keep the strict rubric unchanged. For this development screen, seek gains
over 26 complete sets at six without losing a control success. Report tradeoffs
even on a tie. Only a separate blinded reader comparison can establish an
answer gain. Keep a second follow-up as a costed control for future histories
where the first candidate set may actually lack necessary sources.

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

The memory plane releases evidence. The following contract is for a
separate direct reader on approved synthetic histories. It has no access to
native content, installation credentials, provider memory services or
graph mutation. It returns candidate judgments. A domain owner still
decides whether to accept a claim, close a task or reopen a hypothesis.

### Reader inputs and outputs

The evaluation harness passes the original question, frozen reference
time and ordered packet to the reader. Bind the immutable branch, cut,
authorized source versions, visible metadata, packet digest, declared
language if known, prompt registrations, model, limits and policy to one
run. A packet can contain only whole selected originals and links between
those originals. Derive navigation from visible records and their allowed
metadata. In a reproduction, separately declare any supplied hints.
Neither type of pointer can prove a premise. Never expose private world
state, expected answers, reference sets, internal case keys, index terms
or unselected records to the reader or route selector.

A supplied statement is a proposition to check, with no implied truth.
For open questions, freeze a numbered list of atomic claims from the
question and first draft before review. Freeze the question parts before drafting.
Keep distinct subjects, times,
conditions, negations and requested parts separate. Record unanswered
parts explicitly. Never pass evaluator statements into an open-question
arm. Assess omitted needs separately, including a wholly empty draft.
Do not measure accuracy only over the claims the reader chose to emit.

| Internal value | Required content and constraints |
| --- | --- |
| Claim | One unique positive ordinal in the frozen list, nonblank statement and associated question part. Keep the same identity through all stages. |
| Judgment | Claim ordinal, one of supports, contradicts or unresolved, nonblank explanation, ordered evidence steps and any material gap or conflict. A gap must explain an unresolved decision. A definite answer requires evidence for all decisive premises. |
| Evidence step | Packet source ID, nonblank literal quote and the premise it supports. The owner binds a unique occurrence to the exact source version and half-open UTF-8 byte interval. |
| Check result | A complete typed proposal for this claim, an explicit skip with reason or a rejection with reason. Distinguish these from an unavailable call. Preserve the predecessor for audit. |
| Reader result | Ordered judgments, unknown or uncovered needs and separate optional next steps. Next steps convey no permission. A failed reader yields a recorded failure alongside the unchanged retrieval result. |

Use the [prompt contracts](prompt_contracts.md) for each generated stage.
Bind the adapter, YAML, redaction policy, schema and digest together.
Apply recursive sanitization before rendering and tracing. If sanitization
would change source evidence, withhold the call. Treat message content as
data. Use the closed decoding rules in [trial data contracts](#trial-data-contracts)
and the exact registered schema. Reject duplicate or unknown fields,
aliases, coerced types, out-of-range ordinals and unknown alternatives.
Require one result per requested ordinal (per ordinal and pair for time), including explicit skips where
allowed. Missing, duplicate, extra or misaligned rows invalidate the batch.
Bind by ordinal, never by response order. After shape validation, an
invalid proof rejects that claim's entire proposal, leaving siblings intact.

### Draft, passages and review

1. Draft from the fixed originals and clock. Request a short chain of
   premises for each verdict. This stage may replace the draft citations
   while keeping the verdict fixed. Record every removed source. A failed
   chain leaves a diagnostic draft and a proof gap. Draft IDs alone
   cannot establish a supported answer.
2. Validate **every** passage before counting sources. Match original
   bytes exactly, without folding case, whitespace or accents. Reject
   absence, ambiguity including overlapping occurrences, invalid boundaries,
   repeated or overlapping spans in the same proof, and unknown sources.
   Adjacent disjoint quotes are legal. Retain all ranges, including two
   premises on one source. Count each source once per claim. A repeat or
   forward does not create another witness. Example: a single note can
   both retire an old badge and identify its replacement.
3. Before seeing a review, flag an unresolved draft, failed or missing
   chain, removed source, different conclusions on the same cited set,
   or an affirmative with a potentially relevant uncited later reply.
   For the latter, use visible reply links from the last cited message
   in chronology and overlap with analyzed claim terms. This signal can
   request a check but cannot invalidate evidence on its own.
4. If any claim is flagged, review the batch once. Ask for the verdict,
   quoted premises, rationale and a separate reading of what the draft
   rationale implies, including an unclear option. A flagged change
   requires an intact validated chain. It cannot add sources. Require
   full support for a reversal. An already returned disagreement on an
   **unflagged** claim is eligible only for a different definite verdict
   matching the reviewer's reading of the draft explanation, with the
   identical source set and literal coverage of every original passage.
   No second call. Do not import a changed explanation without checking
   its premises. A rejected rebuttal leaves the previous chain intact.

### Time before escalation

Enumerate comparable event and cutoff mentions from the packet before
asking for their roles. Bind the event, subject, applicable revision,
deadline and comparison operator to quoted premises. Cover every candidate
for each claim as applicable, explicitly uncertain or unrelated. Skip the
call if there are no pairs. Reject incomplete assignments. Only one
unambiguous decisive pair may determine a claim. Require the event in the
current citations, both roles in the proof, all previous sources, an
observed event by the cut and compatible precision, calendar and offset.
The tested subset uses different messages, explicit dates or a uniquely
anchored same local day. Do not guess a zone, day, daylight-saving fold,
event or signer. An unresolved role or competing applicable deadline
cannot authorize a definite time claim.

Compute event time minus deadline in a common time basis. Compare the
signed difference to zero using the stated strict or inclusive inequality.
At equality, "by" passes and "before" fails. A signature one minute
late fails "by" even if the report was read later. Clock arithmetic alone
cannot establish that something happened or that other prerequisites
hold. Lock only the validated comparison on that claim. Keep other
claims eligible. Freeze this post-clock state for all remaining checks.

### Which claims get another check?

Compute and freeze both eligibility sets from the post-clock state,
citation and review diagnostics and visible links **before** inspecting
either optional proposal. Exclude locked comparisons. An unresolved
judgment, failed citation or review check, or a disagreement between the
draft verdict and its rationale that review left unsettled requests an
opposing-proof check. A claim with at least two cited sources requests a
continuity check if it needs the opposing-proof check or a cited message
has a visible uncited predecessor. Only failure of the original citation
chain marks a proof gap. Never route by world, track, expected answer,
future message or evaluation score.

Run at most one batch per eligible check type before retries. If the
registered batch includes other claims, ignore their proposals entirely,
including votes, explanations and sources. Charge the whole batch. Both
checks see the same frozen inputs, never one another's output.

* **Subject continuity.** Use original records and visible navigation.
  Retain all prior sources. Additional originals must already be in the
  packet. Require at least two distinct sources in delivery order. Group
  adjacent passages for one source under the same parent and effect.
  Reject conflicting transitions, cycles, gaps and ambiguous successors.

  Start with one origin, with no parent, as the active source. Every
  later step must cite an earlier active parent. Use exactly these effects.

  | Effect | Can parent later steps and become current? | Retires parent? | Counts toward the linking requirement? |
  | --- | --- | --- | --- |
  | Explicit continuation of identity | Yes | No | Yes |
  | Replacement identifier | Yes | Yes | Yes |
  | Revision of a value | Yes | Yes | Yes |
  | Further fact about the subject | Yes | No | No |
  | Distinction from a different subject or update | No | No | Yes |

  Require both a qualifying link and an advancing step after the origin.
  A single continuation, revision or replacement can satisfy both.
  The declared current source must be the last applicable advancing step.
  A retired parent cannot be reused. A further fact preserves its parent. A distinction can resolve which
  update applies but cannot itself supply the current state. A change
  of identifier alone preserves the applicable value. A later assignment
  can establish a new fact about that holder. Reading several facts in
  order cannot by itself prove they concern the same holder.

  Match the resulting current state against the statement. An established
  match supports it and explicit incompatibility contradicts it.
  Uncertainty and irrelevance supply no vote. An invalid path is rejected.

* **Opposing proofs.** Keep exactly the current source set. Test the
  statement and its negation separately as proven or unproven. Exactly
  one proven side with no gap proposes the corresponding verdict. Both
  or neither require an explicit conflict or gap and propose unresolved.
  A missing progress report, for example, proves neither completion nor
  noncompletion. Missing citations cannot establish a negation.

### Which decision survives?

For each claim, keep the frozen judgment if a validated clock decides it,
no eligible proposal survives, a proposal loses predecessor support, or
definite proposals conflict. Record any conflict. Otherwise consider the
one definite outcome if present, even alongside unresolved. If all valid
proposals abstain, consider unresolved. Apply the table once. A proposal is one indivisible
verdict, rationale and proof. A discarded check cannot count as agreement.
Corroboration here means that both checks propose the same outcome or
that a validated, still-unresolved reading of the draft rationale from
the prior review also points to that outcome. Agreement by the
same model is a decision signal only. It adds no independent evidence.

| First applicable condition | Decision |
| --- | --- |
| Proposed outcome is unchanged | Keep the entire current judgment including citations. No citation repair by combining proofs. |
| Proposed downgrade to unresolved | Accept on corroboration or an original citation gap. A failed rebuttal by itself is insufficient. |
| Proposed reversal of a definite verdict | Require corroboration and a complete proof that resolves the contrary evidence. |
| Proposed resolution of an unknown | Accept a complete corroborated proof. Without corroboration require no competing outcome. A fixed-source proof alone cannot close an original citation gap. |

For equal outcomes choose the complete proof citing fewer distinct originals, then
continuity on a tie. Retain the predecessor when a condition for change
fails. No source pooling, majority vote, iterative re-vote or implicit
fallback to the pre-clock draft.

**Final support check.** Apply the same requirements to retained, replaced
and timed answers. Check literal evidence, attribution, identity, effective
revision, scope, polarity, explanation agreement, contrary evidence and
known omissions against the fixed packet. A literal match alone cannot
validate meaning. If a material qualifier is missing, sources remain in
conflict, or the explanation and verdict disagree, return unresolved with
the gap and only verified passages. In particular, the absence of a
qualifying report cannot be presented as evidence of a failed check.
Preserve unresolved competing reports with attribution. Never convert a
failed call into a successful abstention. Bind any displayed conclusion
to the final judgment. No later prose pass may reverse it or add facts.

For this trial separate the reader's proposed support from its assessment.
Enforce shape, provenance, role bindings, arithmetic and structured
contradictions before returning any candidate. Check semantic sufficiency
and agreement of prose with the verdict by blinded human review of the
rendered question, packet and output, with an explicit pass, fail or
uncertain for each. Do not assume a sentence can be verified by a substring
or count a missing review as a pass. Keep unreviewed outputs provisional.
The evaluator records failures without editing or rescuing sealed answers.

The prototype's strict source-ID scorer and historical draft fallback
remain unchanged for comparison. They can credit a correct ID set even
when support failed. Record final support failures and explanations for
independent inspection in addition to those scores. This extra safeguard
is specified here. The historical results do not measure its effectiveness.

### Failure, recovery and cost

The direct evaluation runner owns one bounded attempt ledger. Freeze
the eligible input and profile, candidate and packet order, claim list,
stage dependencies and requests before comparing outcomes. Bind reuse to
the authorized run, exact snapshot and input bytes, model and registered
prompt versions, stage, policy and upstream response digests. Matching
requests can share one response across arms. Keep scoring keys separate.
Reject changed input, mismatched model, response or receipt, stale grant,
incomplete ancestry and cross-branch reuse. Resume only from verified
completed work. Reserve attempt and spend capacity before dispatch. Count
retries, invalid replies and ambiguous timeouts. If a response or charge
cannot be reconciled, mark it unknown and stop before exceeding the cap.
Fence writes to a single run owner and ignore late results after cancel.

A stage with no eligible inputs is skipped. A well-formed but invalid
proposal is rejected with its reason. Missing transport results, malformed
batches, interrupted work and exhausted budgets leave dependent cells
incomplete. Retry only within the same registered limits and authorization.
Keep independent completed work and the separate retrieval measurement.
Withhold incomplete cohort scores. Do not let a reader failure trigger
more retrieval, broaden disclosure or alter a committed record. Keep
sealed synthetic evidence inside the evaluation boundary. Report counts,
rejections, reuse, tokens, total provider seconds, measured elapsed latency
and actual or unknown spend separately. Do not put source content or
credentials in telemetry.

A future hosted reader needs an independently authorized egress decision for
each source and recipient, [prompt contracts](prompt_contracts.md), recursive
sanitization before rendering or tracing, strict transport and schema checks,
domain and provenance validation, and separate commit policy. A local read
grant alone is insufficient. The recorded comparisons use live and reused
responses to synthetic inputs.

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
| Secondary indexes | Verify that standard retrieval searches both authorized indexes. Compare raw, entity, Q&A and combined at fixed budgets. Test missing and below-cutoff mentions, stale answers, uncited dependencies and branch changes. | Standard retrieval silently skips an available authorized index. A disallowed hint changes any hit, statistic or traversal. A generated field reaches the reader. The raw control fails to reproduce original text search. |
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

### Comparing the design outside Vineyard

Freeze the policy before examining new answers. Use the bilingual
[development worlds](../../evals/source_extraction/belief_worlds/README.md)
for transfer checks. Meridian exercises reopening and warranty, Larkspur
competing revisions and bookings, Harborlight handoffs and scoped access.
Review the visible evidence for each question and branch, including
alternative sufficient sets, unknowns and disqualifying counterevidence.
Keep translations, forks and paraphrases together. These worlds are
development data. Reserve genuinely untouched businesses for later testing.

Compare original search and reader, joint selection with completion,
isolation and citation construction, and the complete routed reader.
Also give the same reader evaluator-selected sufficient originals as a
separate diagnostic control. Never use those selections in normal search,
routing or model prompts as labels. For genuinely unanswerable questions
supply the reviewed visible context and test abstention. Keep model,
authorization, clock, questions, scorer and comparable resource ceilings
fixed. Compare readers on identical packets to isolate reasoning. Report
selection effects separately when packets differ.

Report by world, language and knowledge, execution or solver question.
Count complete evidence, correct and grounded decisions, exact source sets,
citation precision and recall, unsafe affirmatives, passing histories and
paired gains and losses. Inspect errors against original responses, including
correct decisions with deficient explanations. Report denominators and
incomplete cells. Count each private new call once in actual spend and
include shared work once per standalone estimate. Freeze quality, cost and
latency acceptance limits before evaluation. No policy promotion on a
single tuned world, missing results, unresolved evidence leakage or an
unexplained safety regression.
