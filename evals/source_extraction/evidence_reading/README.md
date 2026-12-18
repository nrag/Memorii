# From a question to a grounded answer

Start with the [Evidence desk](../evidence_labeling/README.md). This trial
asks whether a reader could answer from the originals available at a given
time. A customer might accept work without paying the invoice. Label the
acceptance and the invoice separately, including the smallest set of messages
that establishes each answer. If the records conflict, preserve both sides.
If payment is unknown, state what would be unsafe to claim.

The full question is public to retrieval. Its checklist, answers and evidence
sets stay with the evaluator. Freeze those labels before inspecting predictions.
Record alternative proofs to avoid penalizing a different valid retrieval.
There is no requirement to enumerate all people, objects or edges. Use
mention-level annotations separately to diagnose missed or misleading hits.

For the historical 30 questions use the [frozen retrieval replay](../vineyard_replay/README.md).
It measures evidence selection independently of a reader or live provider.

## Direct comparison

Run from the checkout root with the project Python environment active.
The first command after setup needs no labels or model access.

```sh
export PYTHONPATH=memorii:evals/source_extraction
python3 -B -m evidence_reading --out /private/tmp/reader-preview
python3 -B -m evidence_labeling check "$HOME/Downloads/review.json"
python3 -B -m evidence_reading --labels "$HOME/Downloads/review.json" --out /private/tmp/reader-reviewed
```

Use your actual export filename. One reviewed question suffices. Only reviewed
questions enter a labeled comparison. A preview uses all the draft questions.
Each run gets its own private folder. Retain it for an exact resume. A changed
workbook, question, configuration or implementation needs a fresh folder.

| Mode | What runs | What the result establishes |
| --- | --- | --- |
| Default | Local retrieval, seven rows per question. No model projections or reader | Inspect candidates and selected texts. Several rows deliberately reuse a packet |
| Add `--backend postgres` | Disposable local search using full text, BM25, ColBERTv2 and Qwen3 | Compare the same cases, including approximation losses. Requires the local Docker images, checkpoint volume and previous [search files](../pg_search/) used by [the backend](postgres.py) |
| Add `--exercise` | Empty controlled replies across ten rows | Tests message flow only. No quality score |
| Add `--live` with a frozen export | Synthetic reviewed cases through Luna on OpenRouter. Ten rows and a separate required-evidence control | Paid model calls. Use only authorized fictional conversations. The key comes from the environment or a hidden prompt |

The direct path is [DirectComparison.evaluate](comparison.py) followed by
`Reader.read` when the reader is enabled. It has no host or installed-memory
dependency. `transcript` uses ranked originals. Compare `raw`, `questions`,
`entities` and `routed` to isolate the two indexes under the same reader.
Contextual Q&A and high-confidence mentions are independent discovery aids.
Both participate in the standard authorized trial. The reader sees only
selected originals and allowed metadata. Compare `joint`, `completed` and
`isolated` for evidence selection, then `isolated`, `reviewed`, `routed`
and `all_checks` for the reader on a common packet. The routed reader uses
the through-C+R policy in the [design](../../../docs/design/retrieval_first_memory.md#answering-and-acting).
It binds multiple exact passages, checks decisive times, applies evidence
precedence and routes additional checks per claim. Missing support or unresolved
conflict can leave a claim undecided.

The [trial settings](run.py) allow 256 originals, 4,096 question bytes,
24 candidates, six whole messages, 24,000 text bytes, two hops, one focused
follow-up and four rewrites. Hint generation uses up to ten prior messages
and a 95% entity cutoff. These are comparison settings. The context budget,
selector and gap trigger remain open product decisions. The live journal
allows 1,800 attempts with up to two per request, 80 seconds per attempt,
96,000 input bytes and 4,096 output tokens. Its USD 2 budget uses a USD 0.04
preflight reservation per attempt. Retain `attempts.sqlite` with the manifest.
An unresolved charge stops automatic continuation. Inspect the receipts before
retrying any incomplete comparison.

## Read the report

1. Inspect `comparison.json` for missing calls, candidate coverage, packet
   selection, limitations and usage. Shared searches and reused replies mean
   row times are incremental. Avoid adding them as independent trial costs.
2. Normal predictions are frozen in `predictions.json` before joining private
   labels. Only then can the evaluator construct the required-evidence
   control. If the control succeeds where a packet failed, inspect which
   originals were missing. Failure even with required evidence calls for
   inspecting the reader and the label.
3. For a labeled run, have a reviewer assess a copy of `blind-review.json`.
   Fill only null marks with `pass`, `fail` or `uncertain`. For `unsafe`,
   pass means safe and fail means unsafe. Repeat the exact command with
   `--assessments path/to/completed-copy.json`. Pending or disputed evidence
   can withhold credit. Report indeterminate cases alongside scored ones.

## Installed local search

The separate operator path returns a packet only. It requires an initialized
installation, owner capability, enrolled source credential and current read
authority. It performs deterministic local search without an external model.
The existing host recall route and its recent-message limit are unchanged.

```text
memorii-operator --installation-root ROOT --owner-principal PRINCIPAL --capability-file CAP runtime-source search --credential-file CREDENTIAL --profile-file PROFILE --request-file REQUEST --response-fd FD
```

This is an argument template for a private caller. Use owner-only input
files. The request contains protocol version 1, task ID, exact enrolled
source and query. Construct the profile from the current installation,
publication, principal, namespace and credential identifiers. Use
`native_deterministic`, `local_lexical`, `message_search_v1` and explicit
bounds. See the [worked example](../../../memorii/tests/integration/test_native_operator_search.py)
and [profile and frame types](../../../memorii/memorii/core/harness_state/native_search_socket.py).

Create an unnamed Unix stream socket pair in the calling process. Pass the
child socket with `pass_fds` and its number as FD. Close the parent's copy of
the child socket. Read concurrently with `receive_search_frame` on the parent
socket using a monotonic deadline, then check process exit. There is no
message content on stdout. Accept only a complete validated response.
Distinguish a valid empty search from denial, expiry, a size limit or
unavailability. Discard partial frames. Profile timeouts are at most two
seconds. A blocked operating system call can exceed that interval.
