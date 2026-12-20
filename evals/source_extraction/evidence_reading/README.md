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

On macOS the optional `--live --keychain` combination reads a dedicated
OpenRouter item directly into the runner. Set it up once in your own Terminal
using the command below. Keep `-w` last so macOS prompts for hidden input.
Never include the key in a command, a chat message or a report.

```sh
/usr/bin/security add-generic-password -a "$(/usr/bin/id -un)" -s memorii.evals.openrouter -l "Memorii evaluation — OpenRouter" -w
```

Use a dedicated key with a provider spending limit. To rotate it, repeat
the setup command with `-U` before `-w`. The explicit Keychain mode ignores
the environment key and fails if the item is unavailable. Neither the key
nor a copy in the process environment is needed by the Docker workers.
This setting schedules no future runs.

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

Each complete answer also has three independent, optional marks. Use
`pass`, `fail` or `uncertain` for each, leaving inapplicable marks null.

| Mark | What earns credit |
| --- | --- |
| `factual_accuracy` | The answer attributes observations to the right speakers, objects and times. |
| `inference_quality` | The conclusion follows from the available evidence. Give credit for a defensible working estimate or an explained decision to defer when reports conflict. |
| `confidence_calibration` | The wording distinguishes an inference from a confirmed fact. Silence at a cutoff cannot establish assent or rejection. |

For example, a reader can identify the right dates and a plausible working
date while overstating agreement. Those marks would be pass, pass and fail.
The `reasoning` counts in each summary group separate passes, failures,
uncertainty and unscored answers. Unverified evidence withholds all three
marks. These diagnostics leave strict correctness, safety and grounding
unchanged. Reviewers still assess those separately.

## Paired offline retrieval

Use a completed synthetic Postgres run and its unchanged approved workbook.
Run from the repository root with the project Python environment active.
Choose a new output directory. This command reads a private copy of the prior
journal, checks its original identity, revalidates discovery proposals and
starts the isolated local Postgres and model workers. Missing receipts or
unavailable scoring channels stop the comparison. No provider key is used.

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -m evidence_reading.retrieval_trials \
  --source "$PRIOR_RUN" --labels "$APPROVED_WORKBOOK" --out "$NEW_FOLDER"
```

`DirectComparison.retrieval_trials` compares the existing routed search,
focused identifier lookup, complementary selection, and both together.
Each policy actually selects six and twelve whole originals within 24,000
bytes and 24 candidates. The reader stays off. The original question and
rewrites, validated indexes and local model versions are shared. Timings
include cache reuse and cannot be compared as independent latency samples.

- The experimental lookup can spend one shared follow-up on a literal
  identifier introduced by a selected original when no other original
  in the candidate pool carries it. It uses mixed letter/digit tokens
  with exact spelling. It cannot resolve arbitrary names or numeric-only
  references. Forwarded copies cannot close this gap. A full pool permits
  replacement of expendable tail records within the same cap. Inspect
  `rounds` for the anchor, source, admitted IDs and displaced IDs.
- The selector reconsiders admitted originals, including accounts by
  different speakers, forward origins and revisions. Similarity and a
  shared identifier are discovery clues only. They confer no authority.
- Inspect `baseline_changes` before comparing to the historical run. A
  nonempty list means the old six-message ranking or packet differed.
  Compare baseline sizes to isolate packet size. With focused search
  enabled, the size and selector can also affect the next search.
- The evaluator freezes all eight predictions before scoring. Use
  `metrics.candidates` to diagnose discovery and `metrics.selection` to
  diagnose the final packet. The counts in `summary` refer to these
  stages only. A null reader score carries no answer-quality conclusion.

### Reviewing the evidence contract

Keep the approved evidence sets and strict score frozen. Independently
review each public question and its history, including alternative endings.
Mark as mandatory every source needed to identify the subject, establish
the requested facts, preserve a material conflict, or show the difference
between a report and a confirmation. Retain both authors when the question
asks about agreement or independent confirmation. An earlier version is
essential for a change-over-time question. An unresolved question requires
an explicit cutoff and a check for contrary evidence.

Record extra background separately, including policies or earlier reports
needed only for a longer explanation. If the reader actually relies on that
extra claim, require evidence for it. Treat alternative proofs as complete
sets, without combining fragments from different histories. Never pass these
role proposals to discovery, ranking or the reader. Changes to the approved
workbook require a separate review and a fresh evaluation identity.

## Read the same twelve ranked originals

The direct reader comparison accepts the earlier focused Qwen3 twelve-message
run directory, including its original manifest, predictions and journal.
Use the run digest from the original comparison and the SHA-256 of its
ungraded predictions. Keep the approved bilingual workbook fixed. Use a fresh
output directory for each profile. A changed version or mismatched packet
stops before the provider is constructed.

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -m evidence_reading.ranked_reader \
  --source "$RANKED_RUN" --labels "$APPROVED_WORKBOOK" --run "$RANKED_RUN_DIGEST" \
  --predictions "$PREDICTIONS_SHA256" --out "$OUT"
```

Without flags the experiment reads a private copy of the original receipts.
It verifies the exact sealed prediction, then reuses the same requests to
isolate the final support check. Two receipt reads per successful request
are expected. There are no new provider calls. After verifying that replay,
add `--live` with a different output directory for new evidence-aware
drafts and passage proposals using the dedicated macOS Keychain entry.
Only the selected originals and visible links go to the model. Reusing the
same live command and directory resumes the same journal.

The trial keeps the first twelve results from the frozen 24-candidate order
and renders them chronologically. Inspect `manifest.json` for dangling
identifiers recalculated on that packet. A missing connection can block a
claim using it, including through a forward. Unattributed gaps stay global.
An unrelated sentence can be excluded when the quoted sentences have
complete boundaries. Clipped quotations keep the conservative check.
Opposite definite verdicts on identical statements are withheld. Original
review, clock, quotation and source checks still apply. Every answer remains
provisional pending independent assessment.

Compare `metrics.selection` and `metrics.citations` separately. Withheld
judgments can retain valid passages. The unchanged scorer leaves correctness
unset until assessed. This trial does not re-run retrieval or charge its cost.

## Compare minimal proof and timelines

Use the previous evidence-aware run and its original focused ranking. Pin the
digest and predictions SHA-256 of the evidence-aware run. The default verifies
every control answer offline. Run from the repository root.

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -B -m evidence_reading.reader_trials \
  --source "$RANKED_RUN" --baseline "$EVIDENCE_AWARE_RUN" --labels "$APPROVED_WORKBOOK" \
  --run "$CONTROL_RUN_DIGEST" --predictions "$CONTROL_PREDICTIONS_SHA256" --out "$OUT"
```

After verifying the control, use a fresh output folder and add `--live` for
the three new direct Luna arms on approved synthetic data. Each arm keeps
the same top twelve originals, model, strict proof rules and scorer.

- Minimal proof changes draft and passage construction. It asks which
  necessary fact or qualification would be lost by removing each source.
- Timeline indexes literal assertions by question part and attaches original
  sender and record time. The suggested subject and effective date must be
  substrings of the bound quote when present. The reader sees these cues
  only during drafting. Final proof still requires original passages.
- Combined shares the exact timeline request and receipt and uses the minimal
  proof instructions. Its elapsed time excludes shared work on a cache hit.

Repeat the same command for exact resume. A failed timeline leaves both
dependent arms incomplete. Scores are withheld on an incomplete comparison.
For a separate recovery experiment, add `--recover "$FIRST_PASS"` and
`--recover-run "$FIRST_PASS_DIGEST"` to the live command with a fresh output
folder. It verifies the original trial by replay and only revisits exhausted
timeline requests. The alternative prompt selects whole originals by ID and
question part. No subject or effective-date text is guessed. Inspect
`locator_trials` for the affected cells. Compare the common questions
separately. Sum parent and new spend once. A failed or unknown charge never
creates new budget. The direct reader and scorer do not import the
[independent data inventory](../evidence_holdout.md).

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
