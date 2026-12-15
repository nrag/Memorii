# Source extraction evaluation

`labels.jsonl` contains the original 50 fictional English and Spanish notes.
The candidate evaluator checks its SHA-256 before loading it. The corpus is a
development set, not an independent release qualification.

`challenge-v1/graphs.json` adds eight graph-first cases with English and
Spanish realizations: 16 notes covering relationship direction, denials,
offers, conditionals, same-name entities, mixed roles, and event timing.
`challenge-v1/labels.jsonl` is materialized from those annotations; run
`python3 evals/source_extraction/challenge-v1/materialize.py --check` to verify
the source spans. This is another development set, not an independent holdout.
The original 50 notes and their digest are unchanged. Exact-label scoring
can mark a source-language synonym as different from the annotated canonical
predicate; inspect the individual outputs before interpreting such misses.
The challenge follows the original corpus convention of omitting edges for
negated and conditional claims. A correctly represented negative or
hypothetical fact may therefore count as an extra edge; these notes test
absence of a positive asserted edge, not every valid way to represent scope.
The challenge uses `sponsor` as a program-to-person property. A source-literal
person-to-program `sponsor` relation may express the inverse wording instead;
the current exact scorer does not normalize those semantic inverses.

## Current availability

The active command below evaluates **unverified Stanza named-span candidates**
using native Stanza sentence segmentation and source-only fastText language
routing. It does not call Luna, extract relationships or event states, write a
graph, or exercise Hermes. Its exact-span counts are not complete task passes.
The raw Stanza type labels remain unverified; no benchmark label map is used.

The Luna-first class runtime can also be evaluated directly using the same
assets and configuration, as described below. A separate Hermes end-to-end
fallback mode exercises the installed candidate path and scoped read. Its
results remain unverified candidates and are not committed graph facts. The
former two-analyzer evaluation scripts and instructions are preserved as
historical artifacts under `history/`; they are not the active runner and
their old results do not verify this path.

## Run the candidate checkpoint

The runner requires Docker, the existing `memorii-extraction-eval:local` base
image, offline Stanza assets for the configured languages, and compatible
fastText and NumPy 1 Python directories. It builds a separately named local
image that removes the transformer runtime and verifies the excluded packages
are absent. The original image is not modified.

Set these variables to absolute paths:

```sh
export MEMORII_STANZA_CANDIDATE_CONFIG=/path/to/stanza-candidate-config.json
export MEMORII_STANZA_ASSETS=/path/to/stanza-and-language-assets
export MEMORII_FASTTEXT_PYTHON=/path/to/fasttext-python
export MEMORII_NUMPY1_PYTHON=/path/to/numpy1-python

evals/source_extraction/run_extraction_evals.sh class candidate /path/to/empty-results
```

The config contains `language_model` (`relative_path`, `sha256`),
`language_runtime_version`, `minimum_probability_ppm`, `minimum_margin_ppm`,
and `stanza_packs`, an array of the typed `OpenGraphStanzaPack` records. These
records contain only the selected Stanza asset inventory and metadata; language
labels in the corpus are never passed to the detector. Asset hashes and runtime
versions are verified by the extractor. Use the supplied model's own language
routing thresholds and select only locally available packs.

`cases.jsonl` contains each source's detection decision, unverified named
spans, and expected annotations. `summary.json` counts exact source-span
matches, including extra predictions when determining exact span sets. It marks
relationship, event-state, Luna, and Hermes evaluation unavailable. An uncertain
or unsupported source is reported without an invented language or prediction.

## Run the Luna extractor directly

With Docker running and `OPENAI_API_KEY` set privately in your shell, run:

```sh
evals/source_extraction/run_extraction_evals.sh direct live /path/to/empty-results
```

This instantiates the production `StanzaOnlyLunaTransport` once and calls it
once per note. Each request uses the note's text and known language. This path
requires no local model assets. `direct-live.json` records the prompt and
demonstration digests, transport outcome, typed proposal before evidence
binding, evidence that was dropped, and the final scores. Compare this report
with the pipeline or Hermes report to narrow down where a failure starts.
Rejected mentions include the proposed quote and occurrence alongside the number
of exact occurrences in the note.

The [Luna system prompt](../../memorii/memorii/prompts/luna_graph_extraction/v1.yaml)
contains the goal, persona and graph vocabulary, evidence rules, and short
positive and negative examples. The current production request sends the
[base demonstrations](../../memorii/memorii/core/semantic_ingestion/resources/luna_open_examples.v1.json)
and the [planned-event target examples](../../memorii/memorii/core/semantic_ingestion/resources/luna_planned_target_examples.v1.json)
as separate user and assistant turns between the system prompt and the note.
The new pair shows a separately identifiable object linked from its planned
event with `target`, alongside the assignment and schedule.

Preview the four planned-target smoke notes and their expected object links
without a key or Docker:

```sh
python3 evals/source_extraction/run_relationship_validation.py --planned-target-smoke --show-cases
```

Remove `--show-cases` to run the current installed Luna class directly in
Docker. The script uses `OPENAI_API_KEY` from the current shell or prompts
for it without echoing. It makes one call per note, prints each bound target
and exact graph verdict, and saves the normal `direct-live.json` report. Its
exit status is nonzero if the full graph misses on any smoke note. The four
cases are a focused check separate from the validation and sealed test sets.

Set `MEMORII_EXTRACTION_DATASET=challenge-v1` to select the 16-note challenge.
Set `MEMORII_EXTRACTION_LIMIT=2` to try one English and one Spanish note first.
Set `MEMORII_EXTRACTION_MODEL` to override the default `gpt-6-luna`.

### Compare one-call and two-step Luna

Run both workflows on 16 fresh notes (eight English and eight Spanish) with
the same model and exact graph scorer. This command selects the frozen
eight-example persona request as the one-call control.

```sh
MEMORII_EXTRACTION_DATASET=workflow-comparison-v1 \
MEMORII_EXTRACTION_WORKFLOW=compare \
MEMORII_EXTRACTION_BASELINE=persona \
  evals/source_extraction/run_extraction_evals.sh direct live
```

The two-step prototype sends only the note to the first call. The second call
receives the note and the verified mention IDs, types, and exact occurrences.
It proposes relationships and event states that reference those IDs. Each stage
has its own prompt and six examples, three per language. The assertion examples
cover confirmed future assignments, planned states, schedule edges, and
contiguous source citations. [Mention prompt](luna_workflow_prompts/mentions.txt) and
[examples](luna_workflow_prompts/mentions.json). [Assertion prompt](luna_workflow_prompts/assertions.txt)
and [examples](luna_workflow_prompts/assertions.json).

Both workflows use the same source binder. The runner writes `direct-one-call.json`,
`direct-two-step.json`, and `direct-comparison.json` to the printed results
directory. The comparison includes exact graphs and attempts by language. The
full comparison makes at most 48 provider attempts. Use
`MEMORII_EXTRACTION_LIMIT=2` for a quick English and Spanish pair. Omit
`MEMORII_EXTRACTION_BASELINE` to use the currently installed one-call prompt.

### Compare Luna with local Stanza grounding

`compare-hybrid` runs three arms on the same notes. One-call Luna proposes the
full graph. Two-step Luna uses the existing mention and assertion prompts. The
Luna + Stanza arm reuses the one-call proposal and applies local source grounding
before the same binder and exact scorer. The prototype targets citations that
splice two source fragments around a coordinated clause. Luna remains
responsible for entity types, relationships, and event states.

Use the cached Stanza asset directory and the same candidate config described
above. Direct evaluation already has the language label for each note.

```sh
MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-candidate-config.json \
MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-and-language-assets \
MEMORII_EXTRACTION_DATASET=workflow-comparison-v1 \
MEMORII_EXTRACTION_WORKFLOW=compare-hybrid \
MEMORII_EXTRACTION_BASELINE=persona \
  evals/source_extraction/run_extraction_evals.sh direct live
```

The hybrid arm adds zero provider attempts. The full comparison still makes at
most 48 attempts for 16 notes. Start with `MEMORII_EXTRACTION_LIMIT=2` to run
one English and one Spanish note. `direct-hybrid-comparison.json` contains the
paired scores. `direct-luna-stanza.json` records the local repairs.

To evaluate Stanza against an existing `direct-one-call.json`, use the same
Stanza paths and select the same dataset and note limit as the original run.
Replay runs with networking disabled and needs no API key.

```sh
MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-candidate-config.json \
MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-and-language-assets \
MEMORII_EXTRACTION_DATASET=workflow-comparison-v1 \
MEMORII_EXTRACTION_WORKFLOW=replay-hybrid \
MEMORII_LUNA_ONE_CALL_REPORT=/absolute/path/to/direct-one-call.json \
  evals/source_extraction/run_extraction_evals.sh direct replay
```

These commands evaluate candidates at the direct class boundary.

### Replay definite article citation boundaries

`luna_stanza_citation_replay.py` compares citation spans before and after
syntax-based trimming of a leading definite article. It uses accepted Luna
quotes, keeps the original entity and relation proposals, and runs the source
binder and exact scorer again. The JSON report includes the before-and-after
citations, covering and exact citation counts, paired graph results, and zero
additional provider attempts. Use the existing Stanza package, pack config,
and assets in an offline environment.

```sh
python evals/source_extraction/luna_stanza_citation_replay.py \
  --report /path/to/direct-entity-typing-candidate.json \
  --corpus evals/source_extraction/entity-typing-v1/labels.jsonl \
  --stanza-config /absolute/path/to/stanza-candidate-config.json \
  --stanza-assets /absolute/path/to/stanza-and-language-assets \
  --output /path/to/citation-replay.json
```

### Compare Luna prompt order

`compare-prompt-order` compares two one-call prompts. The control uses the
selected prompt unchanged. The variant moves grounding, scope, and event-state
instructions next to the goal and puts the existing formatting instruction
last. Both prompts use the same wording, demonstrations, model settings, strict
response schema, source binder, and exact graph scorer.

```sh
MEMORII_EXTRACTION_DATASET=workflow-comparison-v1 \
MEMORII_EXTRACTION_WORKFLOW=compare-prompt-order \
MEMORII_EXTRACTION_BASELINE=persona \
  evals/source_extraction/run_extraction_evals.sh direct live
```

`direct-prompt-order.json` reports paired wins and losses, English and Spanish
scores, prompt fingerprints, and actual attempts. The 16-note comparison makes
at most 32 Luna calls. Omitting `MEMORII_EXTRACTION_BASELINE` selects the current
production prompt as the reference instead of the earlier persona baseline.

### Compare source-grounded entity typing

`compare-entity-typing` compares the original one-call prompt with a variant
that replaces its entity label preference and mention quote guidance. The
variant uses descriptive source wording to pick the most specific supported
open type and copies the exact name or identifier as the mention. Section
order, examples, the wire schema, and the exact scorer stay fixed. The
`entity-typing-v1` corpus has eight English and eight Spanish notes covering
specific source labels, reused names, and ambiguous types.

```sh
env MEMORII_EXTRACTION_DATASET=entity-typing-v1 MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_LIMIT=16 \
  evals/source_extraction/run_extraction_evals.sh direct live /private/tmp/memorii-entity-typing-source-first-live compare-entity-typing
```

The final argument selects the workflow. The runner prints the selected
workflow before dispatch. `direct-entity-typing.json` records paired scores,
typed entities, exact graphs, prompt fingerprints, and actual attempts. The
full comparison makes up to 32 Luna calls.

### Compare few-shot examples

`compare-few-shot` keeps the source-first typing and quote prompt in both
arms and swaps four demonstrations in the candidate. It uses the same number
of English and Spanish examples in each arm. The replacement demonstrations
cover source-supported specific and broad types and exact mention boundaries.
The `few-shot-holdout-v1` corpus uses eight fresh English and eight fresh
Spanish notes and the existing graph scorer.

```sh
env MEMORII_EXTRACTION_DATASET=few-shot-holdout-v1 MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_LIMIT=16 \
  evals/source_extraction/run_extraction_evals.sh direct live /private/tmp/memorii-few-shot-live compare-few-shot
```

`direct-few-shot.json` reports the prompt and example fingerprints, exact
graphs, entity typing and span diagnostics, and actual provider attempts.
The full comparison makes up to 32 Luna calls.

### Compare typing and relationship guidance independently

`compare-prompt-quality` keeps the one-call draft from the LLM-IE comparison
as the shared control. The typing arm adds contrasts for explicit type evidence
and broad fallback labels. The relationship arm clarifies direction and
containment and updates the corresponding Spanish demonstration. All three arms
use the same response schema, source binding, exact graph scorer, and 16 fresh
notes (eight English and eight Spanish). The full run makes up to 48 Luna calls.

From a shell with `OPENAI_API_KEY` already set, choose a fresh results directory.

```sh
MEMORII_EXTRACTION_DATASET=prompt-quality-holdout-v1 MEMORII_EXTRACTION_BASELINE=persona \
  sh evals/source_extraction/run_extraction_evals.sh direct live /private/tmp/memorii-prompt-quality-live compare-prompt-quality
```

`direct-prompt-quality.json` has both paired comparisons, per-language scores,
and exact request fingerprints. Replay the three saved arms with the cached
Stanza configuration and assets to produce `direct-prompt-quality-stanza.json`.
The replay applies the same verified citation trimming to each arm in
network-disabled Docker.

```sh
MEMORII_EXTRACTION_DATASET=prompt-quality-holdout-v1 \
MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-config.json \
MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-assets \
  sh evals/source_extraction/run_extraction_evals.sh direct replay /private/tmp/memorii-prompt-quality-live replay-prompt-quality
```

### Compare event references and relationship labels

`compare-relationship-closure` compares the same frozen one-call draft with
one refined prompt. The candidate checks that every relationship endpoint
refers to a declared entity, including event mentions, and gives canonical
directions for supported relationship meanings. Distinct meanings can still
use new labels. The 16-note holdout has eight English and eight Spanish notes.
`direct-relationship-closure.json` records the usual exact scores and lists
missing relationship references before source binding. The run makes up to 32
Luna calls and uses the same response schema and scorer as prior comparisons.

```sh
MEMORII_EXTRACTION_DATASET=relationship-closure-holdout-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-relationship-closure-live compare-relationship-closure
```

Apply the same offline Stanza pass to both saved arms. The launcher writes
`direct-relationship-closure-stanza.json` with no provider calls.

```sh
MEMORII_EXTRACTION_DATASET=relationship-closure-holdout-v1 \
MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-config.json \
MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-assets \
  sh evals/source_extraction/run_extraction_evals.sh direct replay \
    /private/tmp/memorii-relationship-closure-live replay-relationship-closure
```

### Compare coordinated events and entity types

`compare-coordinated-extraction` uses the prior `grounded-relationships` arm
as its control. Both arms use the same examples, source binding, and exact
scorer. The candidate adds guidance for separating coordinated actions,
assigning each action its grounded actor and targets, and choosing a type from
the explicit source description. There are eight fresh notes per language and
at most 32 provider calls.

```sh
MEMORII_EXTRACTION_DATASET=coordinated-extraction-holdout-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-coordinated-extraction-live compare-coordinated-extraction
```

Replay both arms locally after the live run. With
`MEMORII_STANZA_TRIM_PUNCTUATION=1`, this writes the punctuation experiment to
`direct-coordinated-extraction-stanza-punctuation.json`. Omitting the option
uses the previous pass and writes `direct-coordinated-extraction-stanza.json`.

```sh
MEMORII_EXTRACTION_DATASET=coordinated-extraction-holdout-v1 \
MEMORII_STANZA_TRIM_PUNCTUATION=1 \
MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-config.json \
MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-assets \
  sh evals/source_extraction/run_extraction_evals.sh direct replay \
    /private/tmp/memorii-coordinated-extraction-live replay-coordinated-extraction
```

### Compare event state and evidence with frozen eval splits

`event-integrity-v1` has three splits. Each scenario's English and Spanish
versions stay together, and scenario instances and source sentences are
disjoint across splits.

| Split | Use | Notes |
| --- | --- | ---: |
| Training | Inspect errors, write prompt rules, and draw examples | 16 previously exposed coordinated notes |
| Validation | Compare frozen variants and choose a candidate using aggregate scores | 8 fresh EN and 8 fresh ES |
| Test | Confirm a selected prompt once before adopting it | 8 separate fresh EN and 8 separate fresh ES |

Only training examples may inform prompt edits. Earlier inspected benchmarks
are development evidence. Keep validation and test examples out of the prompt
and its demonstrations. If a validation or test case is used for prompt work,
move the whole scenario group into training and create a fresh holdout for the
affected comparison.

The control is the exact `coordinated-events-and-types` arm from the prior
live run. The candidate edits the instructions for representing a completion
once, quoting each action verbatim with a shared target, and retaining explicit
negative edges. The one-call transport, response schema, examples, graph
scorer, and Stanza code are shared. The report records the split and counts
repeated completion records separately, including exact duplicates that the
graph scorer counts once.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-event-integrity-validation compare-event-integrity
```

Replay both sides using the same Stanza settings as the previous coordinated
comparison. This writes `direct-event-integrity-stanza-punctuation.json`.

```sh
env -u OPENAI_API_KEY \
  MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
  MEMORII_STANZA_TRIM_PUNCTUATION=1 \
  MEMORII_STANZA_CANDIDATE_CONFIG=/absolute/path/to/stanza-config.json \
  MEMORII_STANZA_ASSETS=/absolute/path/to/stanza-assets \
  sh evals/source_extraction/run_extraction_evals.sh direct replay \
    /private/tmp/memorii-event-integrity-validation replay-event-integrity
```

After choosing the prompt on validation, use the same commands with
`event-integrity-test-v1` and a separate results directory for the final
comparison. Keep the prompt and Stanza settings fixed for that run.

### Compare event mention boundaries

`compare-event-spans` keeps the previous coordinated prompt as the control.
The treatment retains the event-integrity denial and duplicate completion
rules. Its event-span guidance comes from the training split and distinguishes
the event mention from the supporting assertion. Use the same frozen EN/ES
validation notes, Stanza passes, and exact scorer.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-event-spans-validation compare-event-spans
```

For offline scoring, use the same Stanza environment as the preceding
comparison and run `direct replay /private/tmp/memorii-event-spans-validation
replay-event-spans`. This creates `direct-event-spans-stanza-punctuation.json`
when punctuation trimming is enabled. The test split remains reserved.

### Compare completion and target evidence

`compare-event-evidence` uses the same coordinated control and validation split
as `compare-event-spans`. It keeps the span, denial, and duplicate completion
guidance in the span candidate. The two additions distinguish the full event
mention from its state cue and ask for the shortest sufficient verbatim
evidence for each `target` edge. The training split is the source for these
changes. Provider schema, demonstrations, source binding, scorer, and Stanza
passes stay fixed.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-event-evidence-validation compare-event-evidence
```

Use `direct replay /private/tmp/memorii-event-evidence-validation
replay-event-evidence` with the previous Stanza environment. With punctuation
trimming enabled, the report is `direct-event-evidence-stanza-punctuation.json`.

### Compare target citations on the span baseline

`compare-target-citations` uses the exact `event-span-refinement` prompt as its
control. The candidate adds a target-citation instruction derived from the
training split. Event mentions, endpoints, state and denial instructions,
examples, source binding, the Stanza pass, and exact scorer stay fixed. The
comparison uses the same EN/ES validation set.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-target-citations-validation compare-target-citations
```

Use `direct replay /private/tmp/memorii-target-citations-validation
replay-target-citations` with the previous Stanza environment. With punctuation
trimming enabled, the report is `direct-target-citations-stanza-punctuation.json`.

### Compare one sentence in the relationship evidence section

`compare-target-evidence` keeps the exact `event-span-refinement` prompt as
control. The treatment adds one training-derived sentence to the existing
relationship evidence paragraph. The earlier `compare-target-citations`
treatment remains available with its original wording and placement. Both
arms use the frozen EN/ES validation set and the existing scorer and Stanza
passes.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-target-evidence-validation compare-target-evidence
```

Use `direct replay /private/tmp/memorii-target-evidence-validation
replay-target-evidence` with the previous Stanza environment. With punctuation
trimming enabled, the report is `direct-target-evidence-stanza-punctuation.json`.

### Shorten saved target citations with Stanza

Set `MEMORII_STANZA_TRIM_TARGETS=1` on a direct comparison replay to add the
optional target-citation pass. It uses boundaries and dependency information
from Stanza on already-bound target edges. It preserves the typed graph and
the existing scorer. The launcher writes a separate report ending in
`-stanza-targets.json` or `-stanza-punctuation-targets.json`, according to the
punctuation setting. The report records each target citation repair. No
provider calls are made.

### Direct extraction baseline

Use the `standing-relationship-examples` arm of
`compare-event-anchors-and-standing` as the control for future direct Luna
comparisons. It uses the event-span system prompt, 20 demonstrations, and the
Stanza scope and punctuation replay. Its selection run scored 6/8 complete
English graphs and 7/8 complete Spanish graphs after Stanza. As the control
in the two paired anchor runs, it scored 5/8 EN and 5/8 ES, then 6/8 EN and
4/8 ES. The anchor candidate recovered English binding in both runs and
lost a Spanish standing and denial match in the first run. Keep the standing
demonstrations as the control.
The final test split is reserved for the selected prompt after tuning ends.

The baseline's wire fingerprints are:

| Asset | SHA-256 |
| --- | --- |
| System prompt | `59c9ff6e327334c1b21a2d68d772f9276b2edc24ffc31a0a670a8deb12fea0aa` |
| Demonstration messages | `23c22444bf0708b392287a098b2c5a5ca7a4565e35043071730eeba7be744883` |
| Response schema | `8e4a67e7ba9a3d498e030c0933485d7442d27346f096dae135419b00ee74e810` |

### Compare bilingual relationship demonstrations

`compare-relationship-examples` keeps the exact span system prompt and its
eight original demonstrations. The treatment appends four EN/ES training
pairs for standing relationships versus events, shared targets, repeated
verbs, and quoted denials. All demonstration graphs pass the source binder.
The frozen validation set, model, schema, Stanza replay, and scorer are shared.

```sh
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    /private/tmp/memorii-relationship-examples-validation compare-relationship-examples
```

Use the same Stanza scope and punctuation options as the span comparison for
`direct replay /private/tmp/memorii-relationship-examples-validation
replay-relationship-examples`. The replay writes
`direct-relationship-examples-stanza-punctuation.json` without provider calls.

### Compare repeated-event anchors and standing relationships

`compare-event-anchors-and-standing` compares two independent changes against
the frozen `relationship-demonstrations` baseline. The `repeated-event-anchors`
arm adds one rule for resolving repeated verbs in relationship and state evidence.
The `standing-relationship-examples` arm appends two training pairs covering an
ongoing function alongside a completed or uncertain action. All three arms use
the same extractor, validation cases, response schema, and scorer. The live run
allows one Luna call per note per arm, up to 48 attempts on 16 EN/ES notes.

On the local validation machine, run the comparison and its replay together:

```sh
python3 evals/source_extraction/run_relationship_validation.py
```

The launcher uses an exported `OPENAI_API_KEY` if available. Otherwise, it
prompts in Terminal with input hidden. It passes the key to the live run and
starts the offline replay after the live run succeeds.

To run the comparison and replay separately:

```sh
results="$(mktemp -d /private/tmp/memorii-event-anchors-standing.XXXXXX)"
MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_EXTRACTION_BASELINE=persona MEMORII_EXTRACTION_MODEL=gpt-6-luna \
MEMORII_EXTRACTION_LIMIT=16 \
  sh evals/source_extraction/run_extraction_evals.sh direct live \
    "$results" compare-event-anchors-and-standing

MEMORII_EXTRACTION_DATASET=event-integrity-validation-v1 \
MEMORII_STANZA_TRIM_PUNCTUATION=1 MEMORII_STANZA_TRIM_TARGETS=0 \
  sh evals/source_extraction/run_extraction_evals.sh direct replay \
    "$results" replay-event-anchors-and-standing
```

Use the same local `MEMORII_STANZA_CANDIDATE_CONFIG` and
`MEMORII_STANZA_ASSETS` as the baseline. The offline replay writes
`direct-event-anchors-and-standing-stanza-punctuation.json` with all three arms.
Use the frozen validation split for selection and reserve the test split for
the final prompt.

### Repeat the event anchor comparison

```sh
python3 evals/source_extraction/run_relationship_validation.py --repeat-anchors
```

Run two paired comparisons on the 16 English and Spanish validation notes.
The control uses the standing relationship demonstrations that scored 13/16
complete graphs after Stanza. The candidate changes only the instructions for
relationship and completion anchors when a verb repeats inside their evidence.
The script prompts privately once if the key is missing. It allows up to 64
live attempts in total and replays each pair offline with the same Stanza
settings. The printed output directory contains `run-1` and `run-2`. Each
contains `direct-repeated-event-binding-stanza-punctuation.json` and its live
inputs.

### Evaluate the frozen standing prompt on the test split

After selecting the prompt on validation, run this once:

```sh
python3 evals/source_extraction/run_relationship_validation.py --final-test
```

The launcher checks the standing prompt and demonstration fingerprints, uses
one Luna call per note on the sealed split, and runs the Stanza scope and
punctuation replay offline. It prints a directory containing `direct-standing.json`
and `direct-standing-stanza-punctuation.json`. Treat these as final test
results and keep the test notes outside future prompt tuning.

### Compare future assignments and contextual entity types

```sh
python3 evals/source_extraction/run_relationship_validation.py --assignment-typing
```

The `future-assignment-rule` arm restores the instruction for a confirmed
future action beside a historical occurrence. The `contextual-entity-types`
arm appends four bilingual training demonstrations. The frozen standing
prompt is the shared control. The output directory holds `regression` for
the existing EN/ES validation set and `focused` for the separate EN/ES set
with future assignments, uncertain actions, and contextual entity typing.
Each set has 16 notes, for at most 96 live attempts across the three arms.
The offline Stanza pass uses the same scope and punctuation settings for
all arms. The test set is separate from both comparisons.

### Compare full planned graphs and type specificity

```sh
python3 evals/source_extraction/run_relationship_validation.py --focused-graph-types
```

This run uses the frozen standing prompt and the 16-note focused EN/ES
validation set. The `planned-assignment-graphs` arm appends two bilingual
training pairs that demonstrate the event, `planned` state, and `assigned_to`
link together. The `type-specificity-examples` arm appends two different
training pairs that distinguish category-defining context from incidental
modifiers and preserve a general label when the source lacks a subtype.
Both arms share the same prompt text, response schema, Stanza replay, and
scorer. Expect up to 48 live attempts and a replay report named
`direct-planned-graphs-and-type-specificity-stanza-punctuation.json`.

### Confirm planned assignments on fresh EN/ES validation

```sh
python3 evals/source_extraction/run_relationship_validation.py --confirm-planned-assignments
```

The comparison uses the exact standing prompt and the previously measured
`planned-assignment-graphs` arm. The new validation set has six confirmed
assignments and two unconfirmed actions per language. It takes up to 32 live
calls and runs the same Stanza replay offline. The printed directory contains
`direct-planned-assignments-stanza-punctuation.json` and its source reports.

### Compare English assignment example edits

```sh
python3 evals/source_extraction/run_relationship_validation.py --english-assignment-edits
```

The fresh 16-note EN/ES validation run shares the frozen standing baseline
and unchanged planned-assignment arm across both A/B comparisons. One edit
shortens just the English `scheduled_for` evidence in a training example.
The other independently replaces one English example to show an accepted
responsibility next to a still-open offer. Both preserve all Spanish examples.
Expect up to 64 live calls and the same offline Stanza replay. The printed
directory contains `direct-english-assignment-edits-stanza-punctuation.json`
and its four source reports.

`run_stanza_schedule_ab.py` replays one or more saved runs of this comparison
with the existing Stanza settings, the assignment article guard, and the
schedule evidence repair as separate arms. Pass each saved directory with
`--comparison`, the two local Stanza paths with `--stanza-config` and
`--stanza-assets`, and an existing destination with `--output-dir`. Add
`--combined` to compare both repairs together against the current pass. It pins
the validation corpus and verifies the original replay before reporting
changes. `stanza-comparison.json` uses the existing scorer throughout.
`scorer-comparison.json` adds diagnostics for the same graph pairs and checks
that exact counts and verdicts agree. These offline options are independent
of the default replay and the production prompts.

### Validate the standing Stanza baseline

```sh
python3 evals/source_extraction/run_relationship_validation.py --standing-stanza-validation
```

The fresh validation corpus has eight English and eight Spanish notes. The
launcher runs the installed direct class with the frozen standing Luna prompt
once per note, then replays each proposal offline using `standing-temporal-v2`.
This baseline includes the standalone schedule and past-occurrence repairs
and uses the same strict exact graph scorer. Expect up to 16 Luna
calls. The printed directory contains `direct-standing.json` and
`direct-standing-stanza-baseline.json`. Earlier experimental reports retain
the Stanza settings recorded when they were generated.

For a saved `standing-combined-v1` validation directory, the offline schedule comparison
runner also accepts `--standing-comparison` in place of `--comparison`. It
compares the combined baseline with standalone date repair using identical
proposals and the strict scorer. This experiment keeps full schedule
assertions and only narrows a uniquely bound date mention.
Add `--standalone-event-articles` to also measure the opt-in repair that
rebinds a common-noun event, its planned action span, and the schedule
citation together. The date-only arm remains in the report as a control.
Use `--past-occurrence` to add the opt-in completed-event citation and date
repair alongside those arms. It keeps the separately grounded performer
and compares every arm with the same saved standing proposals.
Use `--standing-temporal-comparison` with a saved v2 validation directory
to compare calendar-article handling against the standing temporal baseline.
Add `--performer-citation` to include a fronted-date citation repair both
on its own and alongside calendar-article handling. This replay keeps
the performer relationship and completed action intact.

### Compare uncertain-event training examples

```sh
python3 evals/source_extraction/run_relationship_validation.py --uncertain-event-validation
```

The standing control and the training-example candidate use the same 16
fresh EN/ES notes, committed `standing-temporal-v2` replay and strict
scorer. The candidate adds confirmed-versus-uncertain action contrasts.
Expect up to 32 Luna calls. The launcher prints the results directory and
keeps the API key out of the offline replay. It writes `direct-uncertain-events.json`
and `direct-uncertain-events-stanza.json` along with the two arm reports.

`run_schedule_confirmation_ab.py` replays the same saved Luna comparison
with the versioned calendar-type label correction. It also compares committed
Stanza v2 with an opt-in schedule citation guard. Pass the saved experiment
directory with `--uncertain-comparison`, a saved standing v2 validation directory
with `--standing-regression`, local `--stanza-config` and `--stanza-assets`, and a
new report path with `--output`. The strict scorer and raw proposals are the
same throughout. The label-only replay verifies identical bound graphs, and
the citation comparison records per-note changes and regressions offline.

### Compare the LLM-IE whole-document review

This Docker evaluation uses the pinned LLM-IE 1.4.3 whole-document review
extractor. It scores the draft and revision from the same invocation on the
16 English and Spanish holdout notes. The draft uses the source-first prompt,
candidate few-shot demonstrations, and the same strict Luna response schema.
The review sees the original note and the draft. Both outputs pass through
the existing source binder and exact scorer.

With the API key set privately in your shell, run:

```sh
sh evals/source_extraction/run_llm_ie_evals.sh /private/tmp/memorii-llm-ie-live
```

The launcher uses a separate local Docker image and writes
`llm-ie-comparison.json`. The run makes up to 32 provider calls and reports
per-note outcomes and attempts for the draft and review. Quality comparisons
with Stanza replay require applying the same repair to both output sets.

### Tune one Luna stage at a time

Use the fresh `stage-isolation-v1` notes to run the reference and candidate
mention prompts. This sends one mention request per arm and per note. The
report includes span and type scores and the source-verified catalogues for
both arms. [Fresh graphs](stage-isolation-v1/graphs.json) ·
[Candidate mention prompt](luna_isolation_prompts/mentions.txt)

```sh
results=$(mktemp -d "${TMPDIR:-/tmp}/memorii-stage-isolation.XXXXXX")
MEMORII_EXTRACTION_DATASET=stage-isolation-v1 \
MEMORII_EXTRACTION_WORKFLOW=compare-mentions \
  evals/source_extraction/run_extraction_evals.sh direct live "$results"
```

After reviewing `direct-mentions.json`, choose one catalogue arm for both
assertion prompts. Run this in the same results directory. The evaluator
rechecks the saved source spans before dispatch and replays the same source and
catalogue for both arms. This run makes no mention calls.

```sh
MEMORII_EXTRACTION_DATASET=stage-isolation-v1 \
MEMORII_EXTRACTION_WORKFLOW=compare-assertions \
MEMORII_EXTRACTION_CATALOGUE_VARIANT=candidate \
  evals/source_extraction/run_extraction_evals.sh direct live "$results"
```

Set `MEMORII_EXTRACTION_CATALOGUE_VARIANT=reference` to use the reference
mention catalogue instead. Use the same model and note limit for both commands.
The output `direct-assertions.json` identifies the catalogue and reports scores
by language. It shows how many expected edges and states can be grounded from
the selected catalogue. [Candidate assertion prompt](luna_isolation_prompts/assertions.txt)

The reference and candidate labels in these commands refer to stage prompts.
The existing `compare` workflow still uses the same one-call control and its
unchanged graph scorer.

To compare a saved prototype JSONL with a saved direct Luna report, run
`compare_luna_reports.py` in the same Python environment. Both runs use the
same strict scorer for typed mentions, directed relationships, source citations,
and event states.

```sh
python evals/source_extraction/compare_luna_reports.py \
  --prototype /path/to/luna-extraction.jsonl \
  --direct /path/to/direct-live.json \
  --output /path/to/comparison.json
```

The report also shows exact scores after projecting to affirmative relationships.
This diagnostic isolates scope differences and keeps the strict score intact.

## Run the Luna-first class runtime

Use the same four asset variables. These modes invoke the new candidate
runtime and score its source-bound proposals; they do not test Hermes, durable
storage or graph publication.

The report retains exact relationship and citation scores. It separately counts
citations that cover the complete labeled evidence span; that diagnostic does
not turn an inexact citation into an exact graph pass. Untyped mentions and
unscored facts or operations also prevent an exact graph pass.
The directed-endpoint diagnostic ignores the predicate label and therefore
shows argument order only; it does not establish that the relationship meaning
is correct.

The fallback mode simulates three failed dispatches and makes no provider calls:

```sh
evals/source_extraction/run_extraction_evals.sh class fallback /path/to/empty-results
```

To evaluate only the new challenge notes at class level, set
`MEMORII_EXTRACTION_DATASET=challenge-v1` for the command. Omitting it keeps
the original 50-note corpus. This selector applies to direct live, class live
and class fallback.

For a live Luna class run, provide the key privately in the shell environment
and run `class live` instead. Docker forwards the variable without printing it.
The model can be changed with `MEMORII_EXTRACTION_MODEL`. Live mode makes paid
provider calls. Results record real provider attempts separately from the
controlled failures used by fallback. Labels, direction, polarity, attribution
and citations are matched exactly. Event states are scored against exact event
spans; literal-valued edges are not scored yet.

## Run Hermes fallback end to end

Use the same four asset variables and run:

```sh
evals/source_extraction/run_extraction_evals.sh e2e fallback /path/to/empty-results
```

The runner selects the installed Stanza-only profile, submits each note through
the normal Hermes completed-turn entrypoint, and reads its unverified candidate
using the returned source receipt and a scoped grant. A local controlled SDK
returns failed responses; the real transport and durable recovery journal
handle those failures. The report counts simulated attempts separately from
actual provider calls, which are zero. It reports candidate scoring separately
from committed graph facts; literal-valued edges and full strict note passes
are not scored. Set `MEMORII_EXTRACTION_LIMIT` for a bounded smoke run; the
original 50-note corpus and its digest are still checked.

For a live Hermes run, set `OPENAI_API_KEY` privately in the shell, set
`MEMORII_EXTRACTION_MODEL` to the desired provider model, and set
`MEMORII_EXTRACTION_MODEL_RELEASE_SHA256` to the operator-supplied identity
digest for that model. The digest records the selected identity; Memorii does
not independently verify the hosted release. Then use:

```sh
evals/source_extraction/run_extraction_evals.sh e2e live /path/to/empty-results
```

The live mode makes provider calls. Its report records lower and upper bounds
for actual attempts from the scoped journal and reports unknown counts when
that read is unavailable. It does not promote an unverified candidate to a
committed graph fact.

## Run the belief extractor world evaluations

The [world catalog](belief_worlds/README.md) contains three development
businesses with English and Spanish histories, isolated replay branches, and
separately loaded graph and decision expectations. From the repository root,
use a Python environment with Memorii installed or point it at the local source.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_evals.py all \
  --output /tmp/memorii-worlds-controlled.json
```

`all` runs cold replay, the follow-on episodes and matched history controls,
and the same incident question against reference, learned, and ablated evidence.
Select `validate`, `replay`, `incremental`, or `decision` to run just that
part. Repeat `--world` or `--language` to select individual realizations.
The default controlled transport exercises the real extraction class and an
in-memory replay consumer with zero paid calls. Decision results grade a
deterministic structured answer and its evidence.

The local Docker launcher uses the existing Stanza image and enrolled assets.
It installs the current source in the container and verifies the installation.

```sh
evals/source_extraction/run_belief_world_evals.sh fallback /tmp/memorii-worlds
```

Use `live` in place of `fallback` to run Luna. Export `OPENAI_API_KEY`
privately before running, or enter it at the hidden terminal prompt. Set
`MEMORII_EXTRACTION_MODEL` to select a model. The launcher accepts the same
runner options after the output directory. The report counts attempted live
calls separately from simulated failures before native Stanza.

The report separates exact admitted facts, qualified proposals, expected
withholding, and intended world facts which the trial policy cannot admit.
Treat these development runs as diagnostic evidence. They exercise the direct
class and a fixture graph in memory.

## Run the OpenRouter judge jury

The [jury design](../../docs/design/belief_world_jury.md) specifies eight
semantic dimensions. The default numeric profile uses Claude Haiku 4.5,
Gemini 3.1 Flash Lite, and Mistral Small 4. OpenRouter grades already-saved
world output. The exact world scorer continues to report its own checks.

To score all eight dimensions on a saved world report from `all` mode,
run the following. The table has one row per world and language, one
column per dimension, and the three individual scores in each cell.
The JSON also includes dimension averages, exact quotes and coverage.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py score \
  --input /tmp/memorii-worlds-live/live.json \
  --backend openrouter --max-calls 144 --output /tmp/world-jury-scores.json
```

Use `train --grading numeric` for a numeric run on training cases or
`score --grading verdict` to replay the categorical scoring path.
The verdict profile uses Mistral Small 4 in its third seat.

By default, numeric training uses 16 single-dimension cases, one EN/ES
pair per dimension, and 18 joint scenario families with one case per language.
It reports 52 rows and plans 912 judge requests for one arm, or 1,824 for an A/B.
The two fixtures have their own reference labels. The table has one row per test
and a dash in dimensions the case does not exercise. The JSON also
reports average quality and `5 − mean absolute grading error` overall
and by fixture. Each fixture must independently clear the gate.
The training gate requires agreement of at least 4.5 per dimension,
model, and language, all planned grades present, and zero critical
grading errors. It writes the report even when the gate fails.
The case text and the judge requests do not include the reference labels.

For only the 16 single-dimension cases, pass
`--training evals/source_extraction/belief_worlds/jury_training_core.json`.
For the joint training scenarios only, pass
`--scenarios evals/source_extraction/belief_worlds/jury_joint_training.json`
and
`--numeric-reference evals/source_extraction/belief_worlds/jury_joint_training_labels.json`
in numeric training mode. The table has 36 rows, each scored across all
eight dimensions. The test fixture holds 18 distinct bilingual scenario
families for the explicit test mode after the prompts are frozen.

### Grade the jury cases by hand

Build a standalone page from the checkout root and open it in a browser.
Use a separate file for the held-out review.

```sh
python3 evals/source_extraction/build_belief_world_grading.py --grade-expanded-vineyard \
  --output /tmp/memorii-jury-grading/training.html
python3 evals/source_extraction/build_belief_world_grading.py \
  --split test --output /tmp/memorii-jury-grading/held-out.html
```

Each page includes its split's cases, source records, candidate answers,
and 0–5 rubric anchors. Existing reference grades stay hidden. A grade
counts as complete once it has a score and rationale. Use **Cite source**
to attach a message or a selected verbatim excerpt, and **Needs
adjudication** for an uncertain grade. Drafts save in the browser when
storage is available. **Export review** backs up complete and partial
work as a fixture-bound JSON file. Use **Import review** to resume on
the same fixture version. Held-out review exports belong with the
held-out review. The page never calls a provider or updates reference files.

The expanded English Vineyard training review uses the longer history
and a candidate written for that history. The world profile is author
background. Grade against the conversation. The **Author review** link
opens the separately maintained expected graph.

Expanded Vineyard starts with a blank grade. Browser drafts and imports
from the original training page carry forward grades for the other
51 cases. Exports identify the expanded case revision. The original
jury input and label files remain the inputs to the automated runner.

For the separate 27-message extraction baseline, run the direct class
with an empty in-memory prior for each message. The Stanza fallback uses
controlled transport failures and the configured local Stanza assets.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_evals.py \
  --world vineyard --extract-only --backend fallback \
  --config "$stanza_config" --assets "$stanza_assets" --output /tmp/vineyard-direct-stanza.json
```

`reviewed_score` compares exact mention spans and types, directed relationships,
and exact citations against the same labels as the review page. It separates
proposals from qualification. Task labels are counted until the extractor has
a typed task result to compare, and property values are not scored here. The
report identifies the label digest and retains `score` for the source-evidence
checks that control the command's exit status. The extractor never receives
the review labels. The replay command measures incremental graph construction
separately.

### Compare contextual extraction

Run `bash evals/source_extraction/run_contextual_extraction.sh --check` with
the same local Stanza settings described in the statement trial. This only
checks dependencies, prompt registrations and local analysis. Omitting
`--check` explicitly opts into paid calls, including limited prior schema
egress. The key stays in the process environment or hidden shell prompt.

The [contextual experiment](../../docs/design/contextual_extraction_trial.md)
uses the 27 English development messages. The two original controls are
`observe` and `expanded`. Both new arms use optional exact quote suggestions.
Only `incremental` sends earlier admitted names, type names and predicate names.
It requires `--allow-prior-schema` on the direct CLI. The two branch messages
each read the same 25-message prefix. All graph changes stay in memory.

Each new arm adds up to two review calls per message. The normalization
response generates both type-only and relationship views. A separate
verifier checks eligible relationships. Two extra English and Spanish
controls test false support. Expect up to 218 calls before retries, at
most 434 with primary retries. Only original results reach the replay
consumer. Support decisions never admit facts.

The new private directory contains four primary reports, `controls.json` and
`comparison.json`. The comparison includes primary traces and losses, detached
review costs, full denominators and gains and losses on completed pairs.
Inspect `incremental.json` under `context.replay` for incident graph coverage
and both branches. Incomplete stages do not earn credit. Review precision
is relative to the annotated rows. No automatic promotion or release gate.
Rebuild offline from the same checkout and interpreter with
`PYTHONPATH=memorii:evals/source_extraction python3 -m belief_worlds.context_comparison DIRECTORY`.

The incremental report also contains a provisional graph for the opening
and each branch. It indexes exact source mentions, claims, separate belief
assessments and evidence. Only the original assessed result enters replay.
The provisional index supplies no prior hints, identity decisions or permissions.
The comparison reports which withheld rows have all cited components indexed.
These counts measure traceability and do not change the strict graph score.

### Compare direct statement extraction

Run `bash evals/source_extraction/run_statement_extraction.sh --check` for an
offline preflight. Set `STANZA_CONFIG` and `STANZA_ASSETS` to absolute paths
for the English configuration and local assets. Set `PYTHON` to the interpreter
and `REPORT_ROOT` to an existing directory if the defaults are unsuitable.

Omit `--check` for the live trial. Use an exported `OPENAI_API_KEY` or enter it
at the hidden prompt. The script compares the original control, a larger
response and timeout budget, optional source mentions, and extra event guidance.
It sends 27 development messages four times via the direct class. Expect 108
calls, at most 324 with confirmed retries. The script prints a new private
directory for four receipts and `comparison.json`. A missing report stops
the run. A completed report with failed evidence checks is retained and the
script returns a failure after comparison.

Read the [trial design](../../docs/design/statement_extraction_trial.md)
before interpreting partial comparisons. Qualification and the strict scorer
are unchanged. To rebuild only the comparison, run
`PYTHONPATH=memorii:evals/source_extraction python3 -m belief_worlds.statement_comparison DIRECTORY`
from this checkout with the same code and environment.

### Direct source discovery

Use `--discovery observe` on the direct command to trace proposals, selection,
binding, verification, independent evidence and the returned graph. Omitting
the flag keeps the existing path. Native opportunities count distinct source
positions only. An available pair earns no relationship credit by itself.

The optional [indexed experiment](../../docs/design/source_discovery.md)
asks one model call to select positions in the original text. Each successful
arm uses 27 calls. Retries can bring the two arms to 162 calls combined.
Run the paid comparison only when intended. Both commands read the same
private configuration and verified assets. Supply `OPENAI_API_KEY` privately
or enter it at the hidden terminal prompt. Use an empty directory per pair.

```sh
export PYTHONPATH="memorii:evals/source_extraction${PYTHONPATH:+:$PYTHONPATH}"
reports=$(mktemp -d "${TMPDIR:-/tmp}/direct-discovery.XXXXXXXX") || exit 1
printf '%s\n' "$reports"
for arm in observe indexed; do
  python3 evals/source_extraction/run_belief_world_evals.py \
    --world vineyard --extract-only --backend live --discovery "$arm" \
    --config "$stanza_config" --assets "$stanza_assets" --output "$reports/$arm.json" \
    || { test -s "$reports/$arm.json" || break; }
done
python3 -m belief_worlds.discovery "$reports/observe.json" "$reports/indexed.json" \
  > "$reports/comparison.json"
```

The individual commands retain the independent evidence exit status. Check
`score` for these checks and `reviewed_score` for strict extraction quality.
`discovery.traces` holds per-source dispositions. `discovery.summary` shows
stage counts, diagnostic gaps, precision, token usage and timing. Unknown
usage remains null. `counts.live_provider_attempt_bounds` distinguishes real
calls from controlled transport. Reports contain private source material.
Keep them local. The comparison reports added and lost zero-based label
positions. Mixed origins, incomplete evidence and incompatible runs cannot
support adoption. Even a positive screen only warrants further testing.

### Direct meaning experiment

The [qualification design](../../docs/design/direct_semantic_qualification.md)
adds an optional Python entry point for a paired experiment. Ordinary
`--extract-only` runs leave it disabled. Use the same private Stanza config,
verified assets, model selection and ordered source digest for both calls.
The operator supplies local GGUF weights with a bundled tokenizer, a native
llama-cpp-python directory, its offline dependencies, and the approved SHA256
values for the checkpoint and runtime. The experiment never downloads assets.
Do not use private credentials for the fallback control.

```python
from pathlib import Path
from belief_worlds.local_meaning_reader import ReaderAssets
from direct_meaning_report import save_trial_summary
from run_belief_world_evals import (
    BUNDLE_ROOT, RunSettings, run_direct_meaning_trial,
)

reader = ReaderAssets(weights, runtime_dir, dependency_dir, weight_sha256, runtime_sha256)
settings = RunSettings("fallback", model, config_path, asset_dir)
control_file = Path("stanza.json")
control = run_direct_meaning_trial(BUNDLE_ROOT, settings, reader, approved_source_digest)
save_trial_summary(control_file, control)
```

Run from a Python process with `memorii` and `evals/source_extraction` on
`PYTHONPATH`. For live evaluation use `RunSettings("live", model, config_path,
asset_dir)` and pass `control=control_file`. Supply the provider key only in
your environment or through the hidden terminal prompt. Save to a different
private path. Live evaluation can incur charges. Each source uses the usual
provider retry policy and a single extraction result for every comparison.

In `meaning_trial` compare `baseline`, `names_only` and `blind_only`. Failures
preserve the baseline in the naming experiment and yield empty blind results.
`comparison_attempted` and `comparison_available` distinguish a missing pair
from a completed comparison. `cases` uses zero-based message and label positions.
Only the original results supply evidence or authority. The in-memory result
contains raw proposal evidence. Export only with `save_trial_summary`. This
drops per-message extraction records, source evidence and reference text while
retaining aggregate scores and anonymous deltas. The local read and comparison
share a 120-second deadline. For this opt-in trial the in-memory graph issues
one snapshot per message with its normal 60-second window plus those 120 seconds.
The snapshot is never renewed. Other runs keep the 60-second default.
`snapshot_expired` identifies expiry, `snapshot_unavailable` identifies a missing
or invalid view, and `authorization_unavailable` identifies a permission failure.

The two feasibility screens measure strict proposal changes on the same
cohort. Use `score_meaning_contrasts.assess_contrasts` separately with frozen
positive and negative member references per language after source-only
reviews finish. Independent annotations are essential for that measurement.
Controlled test responses demonstrate the logic only.

To compare the retained citation and badge prompts on the joint
training scenarios:

```sh
bundle=evals/source_extraction/belief_worlds
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --grading numeric --variant both --baseline-style tailored --backend openrouter --max-calls 1728 \
  --baseline-prompts "$bundle/jury_prompts_numeric_mistral.json" \
  --prompts "$bundle/jury_prompts_numeric_citations_and_badges.json" \
  --scenarios "$bundle/jury_joint_training.json" \
  --numeric-reference "$bundle/jury_joint_training_labels.json" \
  --language en --language es \
  --output /tmp/world-jury-joint-citations-badges-ab.json
```

To isolate DeepSeek's completion limit on the single-dimension cases:

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --grading numeric --deepseek-cap-ab --backend openrouter --max-calls 32 \
  --output /tmp/world-jury-deepseek-cap-ab.json
```

The two arms each send the same 16 DeepSeek requests with a different
output token limit using the frozen DeepSeek prompt pack. The report
captures normalized finish reasons.
This focused comparison does not qualify the entire jury for validation.

From the repository root with Memorii's Python environment active, compare the
general and model-specific verdict prompts on the separate training cases:

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --variant both --backend openrouter --max-calls 96 --output /tmp/world-jury-training.json
```

The launcher reads `OPENROUTER_API_KEY` from the invoking shell or prompts
for it without echo. A full comparison plans 96 requests. Repeat
`--dimension` or `--language` for a smaller comparison. Leave off
`--backend openrouter` to preview the sizes and counts with zero requests.
The training report shows valid votes and exact label agreement for
both variants by dimension, model and language.

The candidate grounded in the first live training run has its own prompt
pack and 48 fresh bilingual training cases. Compare it with the exact
general prompt from the first run using the same new cases for both arms.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --variant both --backend openrouter --max-calls 288 \
  --baseline-prompts evals/source_extraction/belief_worlds/jury_prompts.json \
  --prompts evals/source_extraction/belief_worlds/jury_prompts_candidate_grounding.json \
  --training evals/source_extraction/belief_worlds/jury_training_candidate_grounding.json \
  --output /tmp/world-jury-grounding-ab.json
```

The report records both prompt pack digests. This comparison measures the
eight runnable dimensions on training data. Its cases and examples are
separate from the held-out calibration set.

The focused follow-up compares against the previous tailored prompts.
It reruns 30 of the same English and Spanish training cases across the
five dimensions with repeated or newly observed verdict errors.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --variant both --baseline-style tailored --backend openrouter --max-calls 180 \
  --baseline-prompts evals/source_extraction/belief_worlds/jury_prompts_candidate_grounding.json \
  --prompts evals/source_extraction/belief_worlds/jury_prompts_decision_boundaries.json \
  --training evals/source_extraction/belief_worlds/jury_training_candidate_grounding.json \
  --dimension material_coverage --dimension identity_resolution \
  --dimension relationship_semantics --dimension contradiction_uncertainty \
  --dimension incremental_updates --output /tmp/world-jury-boundaries-ab.json
```

The report labels the previous tailored arm `baseline` and the new arm
`tailored`. Requests for the same model and case run next to each other,
with the first arm alternating. Rate-limited replies remain unavailable.

The identity, relationship and citation follow-up uses the last tailored
pack as its frozen baseline. It evaluates 24 English and Spanish training
cases across the four affected dimensions.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py train \
  --variant both --baseline-style tailored --backend openrouter --max-calls 144 \
  --baseline-prompts evals/source_extraction/belief_worlds/jury_prompts_decision_boundaries.json \
  --prompts evals/source_extraction/belief_worlds/jury_prompts_identity_and_citations.json \
  --training evals/source_extraction/belief_worlds/jury_training_candidate_grounding.json \
  --language en --language es --dimension identity_resolution \
  --dimension relationship_semantics --dimension contradiction_uncertainty \
  --dimension incremental_updates --output /tmp/world-jury-identity-citations-ab.json
```

A vote rejected by evidence binding keeps its `unbound_vote_evidence`
status. Its `evidence_errors` list identifies the validation issue, such
as an unknown source ID, duplicate citation, or nonliteral quote.

Freeze any prompt edits before using the separate calibration cases. The
shipped cases have provisional labels. An independently reviewed label file
can be supplied with `--calibration`.

```sh
PYTHONPATH=memorii python evals/source_extraction/run_belief_world_jury.py calibrate \
  --backend openrouter --max-calls 144 --output /tmp/world-jury-calibration.json
```

The three current worlds are development data.

## Direct relationship discovery

Use `bash evals/source_extraction/run_relationship_discovery.sh --check` to validate
a local Python interpreter, the provider SDK, prompt assets and the English
Stanza pack without a provider call. Set `PYTHON`, `STANZA_CONFIG`,
`STANZA_ASSETS` and an existing `REPORT_ROOT` as for the contextual trial.
The launcher also accepts `TRIAL_DIGEST` for a verified code fingerprint.
Run the same command without `--check` for the paid trial. Enter the key at
the hidden prompt if it is not already exported.

The command processes 25 opening messages and two independent continuations.
It sends each source with bounded, authorized prior schema hints to the configured
model. Stanza suggests literal spans locally. After a successful primary response,
the same model can propose catalogue edits, generate links from exact catalogue
entries and check the new links independently. The maximum is 164 provider calls
including primary retries and the two bilingual verification controls. An ordinary
run with all three review stages and no retries uses 110. No candidate graph is
sent back as prior context.

Each private `direct-relations.*` directory contains `catalogue.json` with
per-message results and the two graph branches, `controls.json` with support
controls, and `comparison.json`. Compare `raw`, `typed`, `expanded`, `combined`
and `screened` on the same primary results. Check availability, precision,
gains and losses, missing tokens, support errors and independent checks.
The opening provisional index measures traceable evidence for withheld rows.
Only the separate strict reconstruction counts confirmed graph rows.
Use the original `run_contextual_extraction.sh` for the earlier four profiles.

A mention tied to competing identities can participate through a local
read-only occurrence. Its original identities remain untouched. A used
occurrence may add an untyped prediction on the same span to the strict precision denominator.

Inspect `arms.catalogue.binding` in `comparison.json`. It counts proposed,
rejected, bound and read-only links. Each message maps one-based slots to
zero-based, end-exclusive character offsets. Each parsed row has its
ordinal, chosen indices, ranges, rejection reasons and accepted review index
when available. Multiple reasons may apply to one rejected row. A null trace
or null rows means that stage was unavailable. An empty row list means there
were no parsed proposals. Raw rejected text is never retained. The independent
controls use the same support prompt as the links they evaluate.

### Direct comparison with relationship guidance

Use `bash evals/source_extraction/run_relationship_discovery.sh --guidance --check`
for the offline preflight. To make live calls use the same command without
`--check`. It uses the same local settings and hidden key prompt. The command
runs all 27 sources directly through the extractor and writes `guidance.json`,
`controls.json` and `comparison.json` to a fresh private directory. With all
stages dispatched it costs 272 calls before retries and at most 326 including
controls. A failed or unnecessary review can reduce this count.

Every message has one primary result and one shared mention catalogue.
Only the original result can advance history. In `comparison.json` inspect
`arms.catalogue` for the control and the following independent comparisons.

- `retained` exposes extra exact Stanza occurrences as untyped link choices.
  `retention` counts newly selectable and omitted slots. Unused slots earn no credit.
- `guided` uses the original slots and up to 16 unordered suggestions.
  `endpoints` counts reviewed relationships with both endpoints available,
  suggested pairs and proposed and bound links. Suggestions never establish a fact.
- `refined` starts with the screened control. Its `edits` distinguish type
  changes and predicate edits, including unsupported edits restored to their
  original labels. Failure to verify leaves the effective view unavailable.

Read `comparisons.screened` for the change on the paired messages. A missing
view contributes no predictions to full scores. Paired scores use only
messages available to both sides. A single lost correct row disqualifies a
gain even if there are more gains elsewhere. The result never switches the
default. The graph and provisional evidence are measured once, on the original
paths. `incremental_cost` counts additional requests per variant. Zero-cost
reuse is explicit. `all_calls` counts shared requests and controls only once.
A missing token count propagates to the affected total. Control failure or an
incomplete comparison makes the result inconclusive.

### Compare mention recovery, entity typing and proposition frames

Run `bash evals/source_extraction/run_relationship_discovery.sh --experiments --check`
with the same local model settings. Drop `--check` for paid requests. The launcher
accepts an exported key or prompts privately. It uses the direct class for the
25-message history, then forks that history for each of two continuations.
It writes `experiments.json`, `controls.json` and `comparison.json` inside a
fresh private directory. The default model is configurable with
`MEMORII_EXTRACTION_MODEL`. With one primary attempt and every ordinary stage
needed, expect 218 requests including two control calls. With primary retries and
two-part verification on every eligible message the upper bound is 299.
The arms share one primary and A+B catalogue per eligible message.

- `arms.catalogue` records the unchanged control. Only the original assessed
  extraction advances history. The provisional graph still uses the control.
- `arms.recovery.adapter_recovery` compares independently valid literal mentions
  with actual returned results on adapter failures. `new_screens` compares
  newly verified links with unscreened candidates. `partial_screens` never count
  as complete. Reused screens cost no extra calls.
- `arms.typing.comparisons.typed` measures type edits on the same screened spans
  and relationships. A null decision leaves the original type intact.
- `arms.propositions.diagnostics` counts selectable endpoints, pairs together in
  one validated frame and directed pairs that bound. `new_links_only` excludes
  inherited links. `verification_change` shows gains and losses when the
  independent verifier filters those new links. Proposed roles have no gold score.

Full scores use all 27 messages. Paired changes require both views. The run
reports extra costs separately, charges shared calls once, and never promotes
a variant. Recovered mentions and verifier opinions have no write authority.

### Replay screened candidates and review missing pairs

First use the archived A+B experiment directory or a complete direct report
from the current implementation. The archived bundle must match all three
digests in `belief_worlds/candidate_archive.json`. Use the project environment
from the repository root. This command makes zero provider requests.

```bash
PYTHONPATH="memorii:evals/source_extraction${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -W error -m belief_worlds.candidate_replay "$INPUT_DIR" \
  --allow-local-processing --output "$NEW_REPORT"
```

Choose a new output path. A missing, mixed or modified historical bundle, a
failed verifier control or a failed independent graph check stops replay.
Current bundles must reproduce the original comparison. Replay rebuilds the
catalogue, original slot order, screened links and recovery from the messages
before loading reviewed labels for strict scoring. The two continuations each
start from the 25-message opening. The local report contains source text and
should be kept private.

- `screened_only` measures the original A+B screens. `arms.control` includes
  full partition recovery and eligible independent mentions. Partial screens
  never grant additional links.
- `arms.normalization` scores vocabulary proposals alone. `arms.pairs` scores
  screened additions alone. `arms.combined` applies both to the same input.
  Compare the paired counts and losses as well as full scores. An unavailable
  message gets no full-cohort credit. Missing arms remain unmeasured.
- `missing_relationships` measures which missing directed relationships could
  be reviewed within 16 unordered pairs per eligible source. A selected pair
  earns no relationship credit. Prior experiments have no answers to this request.
- `cases` records original labels, alternative terminology, the local source
  evidence and separate verifier advice. `provisional` counts scoped candidates.
  `canonical` retains original reconstruction. Only the original direct result
  advances canonical history. No proposed terminology or new links feed back
  into the provider or into subsequent control messages.

For a fresh opt-in direct comparison, use the same `PYTHON`, `STANZA_CONFIG`,
`STANZA_ASSETS` and `REPORT_ROOT` as the experiments profile. Run
`bash evals/source_extraction/run_relationship_discovery.sh --grounded --check`
for local preflight. Dropping `--check` starts paid calls with one shared primary
per message, A+B, recovery, and up to one extra pair request and one fresh
verification per eligible message. With all ordinary stages dispatched once
this is 164 requests including two controls. The upper bound is 272 with
three primary attempts and split recovery on every message. The launcher
writes `grounded.json`, `controls.json`, `comparison.json` and, when checks
pass, `candidates.json` in a new private directory. Omit `--grounded` to use
the existing profiles.

### Offline extraction coverage study

From the repository root, set `INPUT_DIR` to the archived experiments directory
enrolled in `belief_worlds/candidate_archive.json` and `NEW_REPORT` to an unused
private file. Use the direct-class environment. This command makes no provider
calls and requires no API key.

```bash
PYTHONPATH="memorii:evals/source_extraction${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -W error -m belief_worlds.extraction_coverage "$INPUT_DIR" \
  --allow-local-processing --output "$NEW_REPORT"
```

The report contains private source data. Its control is the complete A+B
plus recovery cohort. It rejects different bundles and incomplete controls.
Two independent earlier sources must establish the original inventory record
and a verified link to a participant in an admitted effect. The offline
comparison scores a copy using that participant's terminology. A repeated
label cannot establish identity, qualify a type or authorize a new effect.
The typing table includes each missed occurrence and diagnostic label counts.
The scorer sees reviewed labels only after predictions freeze.

Discovery compares the original page with up to eight offline pages of
16 unordered pairs per source. The distance comparator shares the original
first page and uses the same budget. The denominator counts directed reviewed
rows, including repeated rows. Recovery-only occurrences without slots
stay separate. A coverage hit means the pair could be reviewed. No new
relationships are scored or sent for review.

Admission reports exact original occurrences and recorded effects by delivery.
Direct links require a qualified member ID and occurrence reference. Signed
conditions use their recorded version pairs. A missing explicit link leaves
the provenance join unknown. Reconstruction prerequisites come from the
post-run evaluation and never flow into extraction. The two incident
continuations inherit only the opening history.

### Compare local descriptors, targeted discovery and attributed observations

From the repository root with the local Stanza dependencies available, use
the same enrolled historical input directory, a config that names a local
Stanza pack, its verified assets directory and a fresh private report path.

```bash
PYTHONPATH="memorii:evals/source_extraction${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -W error -m belief_worlds.contextual_extraction "$INPUT_DIR" \
  --config "$STANZA_CONFIG" --assets "$STANZA_ASSETS" \
  --allow-local-processing --output "$NEW_REPORT"
```

The saved provider responses are reused. No provider credential is required.
The private JSON includes the source quotes, type alternatives, original and
proposed review ranks, the exact observations readable in each branch and the
original strict scores. A scheduled pair has no answer until separately
reviewed. See [the design and development results](../../docs/design/contextual_extraction.md).

The same command compares semantic typing with the participant reference.
`semantic_vs_participant` separates declared field types, analogous participants
and the combination. `semantic_evidence` records the exact source and field or
relation behind each decision. These type proposals stay outside the saved
provider output, graph updates and subsequent messages.

### Compare Luna type reviews on a frozen extraction

Use the directory with the enrolled `experiments.json`, `comparison.json` and
`controls.json`. The launcher uses the repository virtual environment or
`python3` and accepts `PYTHON` as an override. It needs no Stanza model files.

```bash
bash evals/source_extraction/run_type_comparison.sh --check "$INPUT_DIR"
bash evals/source_extraction/run_type_comparison.sh --live "$INPUT_DIR"
```

The first command renders every request offline. Only the second sends source
text and mention proposals to the original Luna model. It uses an exported
`OPENAI_API_KEY` or prompts privately. The enrolled 27 messages require 130
requests with no automatic retries. Pages with no links share an identical
request across treatments. The report counts the dispatch once and marks reuse.

A fresh private sibling directory named `direct-typing.*` receives
`comparison.json` after each message. The final report records the fixed
baseline, strict paired results for plain review, relationship context,
structured descriptions and both together, plus per-mention decisions, prompt
digests, latency and tokens. Inspect `status`, `compared` and `excluded` first.
Incomplete comparisons exit unsuccessfully and use the same available subset
for all contrasts. The original extraction and graph remain unchanged.

### Replay the canonical type catalogue offline

Set `INPUT_DIR` to the enrolled extraction directory, `TYPING_REPORT` to the
saved live type comparison JSON and `NEW_REPORT` to a new private file. From
the repository root, use the project Python environment.

```bash
PYTHONPATH=memorii:evals/source_extraction python3 -m belief_worlds.type_catalogue \
  "$INPUT_DIR" "$TYPING_REPORT" --output "$NEW_REPORT"
```

No provider credentials or local model files are needed. The registered
hashes in `belief_worlds/typing_archive.json` bind this experiment to one
saved run. Read `pooled` for the strict comparison across all messages,
`resolved_types` for separate canonical and subtype proposals, and
`vocabulary_before_source` for the two citations supporting each earlier
term. Each treatment reports its missing messages and the paired result
separately from the full score with baseline fallback. The post-score
`baseline_misses` audit explains how many errors were reachable.

### Compare business class discovery with look-back

Use the same enrolled inputs and a new output file. No model calls are made.

```bash
PYTHONPATH=memorii:evals/source_extraction python3 -m belief_worlds.type_history \
  "$INPUT_DIR" "$TYPING_REPORT" --output "$NEW_REPORT"
```

`arms` compares each view with the original pooled catalogue on 27 messages.
`lookback_vs_arrival` isolates the incremental effect of revisiting history.
`events` records each trigger and revision with witnesses. Nested span hints
are for review only. The two endings have separate comparisons against the
same opening under `endings_vs_frozen_opening`. `audit` uses annotations only
after the predictions have been frozen.

### Direct schema and situation comparison

Run from the extraction checkout. Supply a short, non-sensitive business
description. For a local preflight replace `--live` with `--check`.

```sh
./evals/source_extraction/run_situation_comparison.sh --live \
  --domain "Agricultural machinery rental and field service"
```

The launcher uses the shared checkout's virtual environment by default.
It reads `OPENAI_API_KEY` or prompts privately. The default model is
`gpt-6-luna`. Override it with `--model`. The paid run sends the description
once for vocabulary preparation, then makes 108 extraction requests and
up to 108 independent verification requests. No automatic retries.

All four arms call `SituationExtractor.extract` directly on every English
training message, including both independent continuations. Each call uses
the same business description and one source text. There is no history,
prior graph, Stanza, agent or storage dependency. The control is a fresh
flat graph extraction. Compare `schema` against control for A, `joint`
against control for B, then `combined` against all three.

The run prints a new private report path under
`/private/tmp/memorii-vineyard-replay/direct-situations.*/comparison.json`.
Use `--directory` to change the parent. The runner checkpoints each arm.
Compare `stages.bound` and `stages.screened` for strict scores before and
after verification. Check the paired source lists first. A partial run
reports exclusions and exits with a failure. `cases` contains bound rows,
rejections, role group sizes and verifier decisions. `vocabulary_coverage`
measures exact name overlap after extraction. `by_arm` separates shared
preparation cost from each arm. No proposal becomes a qualified memory.

### Offline replay of schema, terminology and evidence

From the extraction checkout, use the local Python environment with the
existing Stanza assets. This reads the frozen training receipts, checks
the earlier scores and creates a new report. No provider key is needed.

```sh
base=/private/tmp/memorii-vineyard-replay
out=$(mktemp -d "$base/offline.XXXXXXXX")
PYTHONPATH="$PWD/memorii:$PWD/evals/source_extraction:$base/native-deps" \
  "$HOME/Code/Memorii/Memorii/.venv/bin/python" -B -P \
  -m belief_worlds.offline_comparison \
  --directory "$base/direct-relations.wUkCzQyd" \
  --typing "$base/direct-typing.9f671lc_/comparison.json" \
  --situations "$base/direct-situations.wa536zyf/comparison.json" \
  --config "$base/english-stanza.json" \
  --assets /private/tmp/memorii-multilingual-assets --output "$out/comparison.json"
```

`projections.previous.reference` is the retained retrospective baseline.
Each view reports strict gains and losses for earlier vocabulary, spelling
normalization and their combination. `neighbor_diagnostic` simulates
accepting similarity suggestions. `audit` joins reviewed labels only after
all predictions are frozen. Under `evidence`, masked rows measure recovery
of the original quote. A coordinate match on a rejected row cannot establish
its predicate or assertion status. No diagnostic feeds back into extraction.

### E0 through E6 direct extraction diagnostics

Use the extraction worktree and the same local receipt directory used by
the offline replay. With no arguments the following command checks the
archives, reproduces E0, tests citation binding and qualification on
reviewed inputs and renders every prompt without contacting the provider.

```sh
bash evals/source_extraction/run_extraction_diagnostics.sh
```

Add `--live` to run E1 through E6 on the training messages. The runner uses
the saved model and business description. Supply the OpenAI key through
the existing environment or enter it at the hidden terminal prompt.
The maximum is 162 extraction calls and 135 independent checks. Empty
relationship sets skip verification. There are no automatic retries.
Pass `--directory` to relocate the parent containing the saved runs.
The command prints a fresh private directory and checkpoints its
`comparison.json` after each message.

| Arm | Supplied input in addition to current text | Measure |
| --- | --- | --- |
| E0 | Frozen direct outputs, retained and flat controls | Original strict results |
| E1 | Reviewed occurrences with type labels removed | Correct typing |
| E2 | Reviewed occurrences and types | Directed discovery |
| E3 | E2 plus unique unordered pairs | Direction and meaning |
| E4 | Reviewed claims including direction, modality, polarity and attribution | Citation selection and independent local fact qualification |
| E5 | Prior reviewed graph | Extraction with an ideal prefix |
| E6 | Prior source-bound E6 proposals | Extraction with an evolving candidate graph |

Only compare measured outputs. The generic strict score also describes
supplied inputs. For example the E4 relationship names are given to the
model. Their correctness is not a discovery score. E2 and E3 share one
prompt. Pairs are hints, so extra proposals still count against precision.
`before_binding` measures whether a response proposed the participants
and meaning before checking the quote. The normal strict score is unchanged.

The separate offline E4 control supplies even the reviewed quote and uses
the whole assertion as a predicate anchor because no narrower anchor was
annotated. The live E4 arm must select its own quote and anchor. The
independent verifier only screens proposals. Source qualification uses the
existing direct fact rule pack and reports its own reasons. Neither grants
authority to write memory.

E5 and E6 use the same prompt and separate, read-only snapshots. The two
continuations each see exactly the 25 opening messages. E5 exposes earlier
reviewed mentions, directed roles and local referent numbers. E6 exposes
its own earlier bound proposals, including uncertainty, before advisory
verification. Separate local references remain distinct. A failed E6
opening extraction excludes dependent messages. The offline saved-flat
history is used only to exercise graph assembly and prompt rendering.
The `paired` comparisons use shared successful messages and list exclusions.
Historical E0 uses earlier prompts, so compare E5 against E6 for the effect
of changing prior history.

### Direct occurrence comparison

From the extraction worktree, use the first command for the offline comparison
and the second for the optional live supplement. Both require the saved
training archives and the pinned `object-population-live.fuw87q00/comparison.json`
under `/private/tmp/memorii-vineyard-replay`.

```bash
bash evals/source_extraction/run_object_comparison.sh --preserve-mentions
bash evals/source_extraction/run_object_comparison.sh --preserve-mentions --live
```

| Arm | What is scored |
| --- | --- |
| `baseline` | Frozen P4-A results. |
| `representatives` | Grouped joint relationships plus the separate grouped scalar pass. |
| `occurrences` | The same A+C outputs with every original typed occurrence restored. |
| `broad` | The saved combined outputs, including all grouped supplemental answers, on the same full catalogue. |
| `constrained` | A+C plus open fields whose literal endpoints share a predicted proposition. |

Each case has a `representatives.groups` receipt with full-catalogue indices
and `literal_positions` in representative order. The graph scorer requires
one unambiguous starting entity in the evaluated view. A repeated mention
can make a question unavailable on the full catalogue.

Offline, the constrained arm filters previously proposed supplemental links.
It cannot propose new links for restored aliases. Its report stops before
screening. Live, only the narrowed field pages and changed verification batches
go to Luna via OpenRouter. The original grouping, joint predictions and scalar
pass stay frozen. Costs include only new requests and their retries. The script
uses an exported `OPENROUTER_API_KEY` or prompts privately. Append
`--resume /absolute/path/to/comparison.json` to resume that exact trial.
Omit `--live` to preview a live checkpoint without sending anything.

### Standard extraction metrics

The direct comparison prints precision and recall for each measured stage.
The JSON stores the same results under `arms.<arm>.standard_metrics.<stage>`.
Each row covers only the messages measured for that arm and stage. An
undefined rate appears as `n/a` in the terminal and `null` in JSON.

| Metric | Match rule |
| --- | --- |
| Entities | Exact source occurrence and type. Mentions also report span-only performance. |
| Relationships | Both exact occurrences in the right direction, the predicate, modality, polarity and attribution. Citation equality is tracked separately. |
| One end | A proposed relationship has the right meaning and exactly one correct endpoint in its proper role. Match remaining proposals and expected edges one-to-one within a message, excluding full hits. This earns no credit. |
| Properties | Correct owner, field, value, modality, polarity and attribution. |
| Only one present | Just one of the two expected occurrences was extracted, even if no relationship was proposed. This measures mention coverage separately. |

### Independent relationship review

Run from the extraction worktree. This opt-in trial uses the same 27 training
messages and the preceding archives, including the pinned comparison and
progress journal in `occurrence-population-live.lhxeltxw`. The first command
is offline. The second sends the new field and review requests through
OpenRouter. Use the private key prompt or an exported `OPENROUTER_API_KEY`.

```bash
bash evals/source_extraction/run_object_comparison.sh --relationship-review
bash evals/source_extraction/run_object_comparison.sh --relationship-review --live
```

Each comparison uses the full original typed catalogue. In this mode
`baseline` is A+C, `control` is P4-A and `prior_supplement` is the previous
constrained A+B+C. All three must reproduce their archived scores.

| Independent treatment | What changes |
| --- | --- |
| `entity_pairs` | Ask about one literal witness per distinct, unbound directed object field. Keep the standard full verifier batch. |
| `small_batches` | Review the original A+C links in order, up to three per request. |
| `single_claim` | Review one A+C link per request. |
| `typed` | Review the original full A+C batch with the predicted endpoint types and schema declaration. |

The offline pair result filters earlier answers. It measures the effect
of removing proposals and cannot predict new model responses. Inspect
`selection` for per-source witnesses and `request_plan` for changed calls.
Unchanged batches reuse their full decision record. Offline scores for new
arms end at evidence binding. A live screen requires every page for a
source. Only exact duplicate requests share a receipt. Costs include new
dispatches and retries, excluding the historical trials. Append
`--resume /absolute/path/to/comparison.json` to the live command to recover
from interruption. Omit `--live` to preview a live checkpoint without sending.

### Direct object and field comparison

Run from the extraction worktree. The first command binds saved training
outputs locally. The second uses Luna via OpenRouter for new decisions.
An interactive terminal prompts privately if `OPENROUTER_API_KEY` is unset.

```bash
bash evals/source_extraction/run_object_comparison.sh
bash evals/source_extraction/run_object_comparison.sh --live
```

Both use the pinned completed referent comparison and earlier discovery
archives in `/private/tmp/memorii-vineyard-replay`. The offline run also
requires the pinned proposition mapping report. Each trial prints a new
directory under that root and writes `comparison.json`. Live trials journal
each dispatch beside it. To resume after an interruption, append
`--resume /absolute/path/to/comparison.json` to the live command. Omitting
`--live` on resume previews the remaining work without dispatch. A failed
or interrupted send still counts towards its three attempts.

| Report arm | Treatment |
| --- | --- |
| `baseline` | Frozen P4-A selected occurrences, joint proposals and independent verdicts. |
| `objects` | Ask for cited groups of same-type occurrences. Repopulate changed catalogues. |
| `relationships` | Retain the joint extraction and examine every still-open compatible owner, field and target. |
| `properties` | Preserve the joint links. Independently populate just the scalar fields. |
| `combined` | Use the grouped catalogue, supplemental relationship questions and separate scalar pass. |

The direct comparison uses 25 opening messages and two independent endings.
The extraction inputs are predicted source occurrences and the caller's schema.
Consult `cases` for original occurrences, grouping decisions and alias indices,
question pages, scalar exclusions, evidence repairs and verdicts. New calls
are shared by identical request and binding. The cost total counts dispatches
once. Per-arm costs overlap. Historical costs are excluded.

Offline, nested same-type spans within one proposition stand in for the
grouping prompt. The earlier field examination supplies available answers.
The completed incremental mapping arm supplies independent candidate values.
These proxies can measure what already exists in the archives. They cannot
predict new model decisions. Compare `repaired` across all offline arms.
The historical `screened` result is in `frozen_comparison`. Live runs add
`screened` to each arm. Only relationships receive independent verification.
Missing pages or verdicts exclude the affected result. Check `paired` for
the messages measured in common and graph coverage before reporting accuracy.

### Direct proposition mapping

Run these commands from the extraction worktree. The first replays the archived
proposals offline. The second requests fresh Luna mapping and independent link
verification through OpenRouter. It uses the existing private shell setting
`OPENROUTER_API_KEY` or a hidden terminal prompt.

```bash
bash evals/source_extraction/run_proposition_comparison.sh
bash evals/source_extraction/run_proposition_comparison.sh --live
```

Both commands require the pinned local training archives under
`/private/tmp/memorii-vineyard-replay`, including the completed resumed referent
comparison. Both reuse the 27 source-only discovery records and the selected
typed candidates. The new report calls the source-only proposition mapper
`baseline` and the history-aware mapper `incremental`. The four earlier results
are separate under `frozen_comparison`. Historical calls incur no new charges.
The offline mapper can assign existing field proposals to their source
propositions. Only the live command can generate new field decisions.

The incremental arm reads its own provisional prefix before each message.
Both continuations start from the same 25 opening messages. The live prefix
contains local mentions and independently supported link proposals. Offline
prefixes use repaired proposals and have no independent verdicts. Check
`dispositions`, `identity_proposals`, `value_occurrence_edits`, and each stage's
losses in `cases`. Each arm reports proposal coverage, scored values, directed
relationships, graph coverage and original attempt costs. An unresolved
proposition or an identity suggestion adds no verified fact.

Use the printed path for each new private `comparison.json`. Preview a live
checkpoint by appending `--resume /path/to/comparison.json` to the offline
command. Append the same option to the live command to continue. Keep the
adjacent `progress.json` with it. The launcher revalidates completed decisions
before dispatching missing calls. A failed opening prevents incremental
descendants from being scored. A partial report exits unsuccessfully.

### Direct referent selection and field examination

Run `bash evals/source_extraction/run_referent_comparison.sh` in the extraction
worktree to replay the pinned training archives offline. Add `--live` for
fresh direct Luna decisions via OpenRouter. The launcher reads the private
`OPENROUTER_API_KEY` or asks with echo disabled. It writes a new private
`comparison.json` under `/private/tmp/memorii-vineyard-replay/referent-fields-*/`.
Use the path printed by that run. No agent, persistent graph or production writes.

The four arms share the frozen discovery and contextual typing inputs. The baseline
uses ordinary population. Referents selects and optionally refines literal anchors.
Fields examines every compatible owner and reference field on the baseline
catalogue. Combined examines the selected catalogue. Within each catalogue the two
arms share scalar proposals. Field examination replaces the ordinary links, so its
answers cannot see earlier relationship predictions. Cost reports count each
physical request once and give separate standalone totals per arm. Fresh decisions,
population, and screening incur charges. Historical input generation is excluded.

Without `--live` or `--resume`, selector choices come from source agreement with incumbent
priority. Field answers come from compatible saved predictions on the same message.
An empty historical field has no observed support. It supplies no negative claim.
This measures replay compatibility only. Live answers need every decision on
each page and the same citation repair and evidence validation as the baseline.
Read the per-stage exclusions before comparing paired scores. A partial result
exits unsuccessfully with the available report preserved.

#### Recovering a direct comparison

Use the original command again with `--resume /path/to/comparison.json`.
Without `--live`, this revalidates the receipts and writes a separate preview
without requesting a key. Add `--live` to run only missing decisions and the
downstream work they unlock. A fresh run without `--resume` starts over.

For a comparison made before checkpoints existed, include
`--sha256 <original-report-digest>` with the original path on every attempt.
The digest must come from the verified run. The original stays intact and
the continuation uses `resumed/progress.json` and `resumed/comparison.json`
beside it. For new trials, keep `progress.json` beside the report. Resume
rejects changes to the checkpoint, inputs or trial implementation. A historical
verification contains only accepted verdicts. Reuse requires an exact match
to the original claim set, bindings and member IDs. New checkpoints keep
validated structured decisions, including the verifier checks.

The three-attempt budget includes historical failures and interrupted sends.
Unknown delivery counts conservatively. Malformed answers and transient
transport failures can retry automatically. A fresh HTTP 400 is reported
without immediately sending the same request again. Fix access problems
before retrying a stopped run. Do not delete the journal to reset attempts.
Each completed large page stays intact. Remaining pages have at most 12
questions and inherit prior attempts for those questions. A missing page
still excludes the entire set of field decisions for that message.

Compare `recovery.new_cost` with `recovery.prior_cost`. Cumulative usage can
be unknown if a provider did not return token counts. Inspect
`recovery.page_outcomes` by page size and policy. Retried questions are a
selected sample, so these totals cannot establish a causal accuracy gain.
The separate `partial_graph` diagnostic skips missing messages and forks
the available opening for each branch. Only `graph` counts for strict scoring.

### Direct population from predicted contextual mentions

From the extraction worktree, run `bash evals/source_extraction/run_contextual_population.sh`
to replay the saved training inputs. Add `--live` to make fresh Luna
population and verification calls through OpenRouter with a hidden key
prompt or the private `OPENROUTER_API_KEY` environment variable. The
launcher prints the private report location under
`/private/tmp/memorii-vineyard-replay/contextual-population-live.*/comparison.json`.
It requires the local archives used by the contextual typing baseline.

The report separates four fixed mention sets, with no new discovery
or typing calls. The baseline retains E0 and contextual type decisions.
Boundaries adds grounded alternatives also located by the archived flat and
grouped extractions. Filtered removes untyped proposals and unsupported
outer phrases enclosing another typed occurrence. Combined applies both
edits. No treatment replaces a baseline class with an alternative's label.
Compare the mention and endpoint tables before population. Only typed
occurrences enter the field catalogue. Identical inputs within a message
share a single reply. Identical bound claims and types share one verifier
vote across catalogues within that message. Each graph applies the vote
independently. Total cost counts each request once.
The standalone arm totals overlap.

**Offline** measures how many old proposals can still bind. Those proposals
originally saw reviewed mentions. Only exact source, occurrence, class,
field and participant mappings survive. No model prediction or verifier
decision is made. Treat these graph answers as a compatibility check.

**Live** sends only the message, observed time, predicted typed occurrences
and applicable schema definitions. Each reply goes through the original
binder and the same binder after deterministic citation repair. Only
repaired relationships go to the independent verifier. Properties remain
unverified. Each graph uses its own local positions. Only a scoring copy
maps properties to reviewed positions by exact typed occurrence.
Unavailable calls exclude the affected views and produce a nonzero exit.
A valid empty catalogue is scored as empty. Compare paired rows and inspect
graph coverage alongside correct answers. No host or storage is involved.

### Direct participant discovery and contextual typing

The selected baseline is the `typing` arm. It keeps the historical E0
occurrences and uses only the grounded contextual class choices. The
other arms remain available for comparison. To reproduce the baseline
from the private archive without model calls, run this from the extraction
checkout with the shared environment activated.

```bash
PYTHONPATH="$PWD/memorii:$PWD/evals/source_extraction" python3 -B -P -m belief_worlds.contextual_archive
```

The frozen report covers 27 messages, 149 exact mentions, 131 exactly
typed mentions and 73 complete typed endpoint pairs. Endpoint coverage
measures whether a link is possible. It gives no credit for a predicate.

From the extraction worktree, run the offline archive controls with
`bash evals/source_extraction/run_participant_typing.sh`. Add `--live` for
the new Luna comparison through OpenRouter. The launcher uses the shared
virtual environment, accepts a private `OPENROUTER_API_KEY` or prompts with
echo disabled. It writes a new private report under
`/private/tmp/memorii-vineyard-replay/participant-typing-live.*/comparison.json`
and prints the exact path. Use the same archive root as the completion trial.

| Report key | Occurrences | Class predictions |
| --- | --- | --- |
| retained | Frozen E0 | Original E0 predictions |
| discovery | Source-only propositions, including nested participants | Open labels from that response |
| typing | Distinct E0 spans with prior labels removed | Schema choices from the original text |
| combined | Same discovery response, with cited role suggestions | Same typing prompt and schema |

Discovery runs once on each of 27 messages. Independent typing takes
33 requests on the pinned spans. Combined typing takes one more request
per group of up to 16 discovered spans within each source. The schema
is the supervised value-free definition used by the population trial.
No reviewed occurrence, instance type or answer is sent. An unavailable
discovery excludes the combined source. An unavailable typing page
excludes that arm for that source. Compare the shared messages in
`common` and the per-source differences in `paired`. The combined path
reuses discovery, so add discovery and combined dispatches to get its
standalone cost. A partial report exits nonzero.

Use the strict mention and typing metrics. The endpoint counts show how
many reviewed links have both ends available. New arms make no relationship
predictions. Ignore the generic scorer's empty relationship results for
these arms. Discovery and typing details include participant evidence
coordinates, rejected bindings and abstentions. No qualification, storage
or host integration runs.

Offline mode exercises the same binders on proxies built from archived
retained, flat and joint predictions. It measures the reuse of those
proposals only. It never requests credentials or evaluates the new model
prompts. The controlled test substitutes the HTTP response only.

### Direct relationship completion

Run from the extraction checkout with the local Vineyard archives available.

```bash
bash evals/source_extraction/run_relationship_completion.sh --live
```

The live command prompts privately for an OpenRouter key if
`OPENROUTER_API_KEY` is unset. It replays the pinned repaired arm on all
27 sources. No new initial extraction is billed. It sends 34 completion
requests for the uncovered pairs and up to two fresh advisory screens per
source. Identical graphs share a screen. One source has no remaining
eligible pairs and still participates in scoring. Neither speech framing
nor scalar normalization is applied. These are direct-class calls on the
supplied schema and typed occurrences.

Without `--live`, the offline proxy intersects earlier bound proposals with
the same offered pairs. All other choices abstain. This exercises the
binder and scorer without predicting how the new prompt performs.
The runner checks the paired, syntax and offline proxy archive hashes.
It writes a private `comparison.json` beneath
`/private/tmp/memorii-vineyard-replay/relationship-completion-{mode}.*/`.
Use `paired.bound` and `paired.screened` for common-source comparisons.
Read `page_results`, `attempts` and `cases` for omissions and rejection
reasons. The archive proxy has no screening stage. A malformed page
excludes the entire source from the treatment. An incomplete live cohort
returns a nonzero exit code with the available measurements saved.

### Direct schema population with Luna

Run the following command from the extraction checkout. The operator enters
the OpenRouter key privately if `OPENROUTER_API_KEY` is unset.

```sh
bash evals/source_extraction/run_schema_population.sh --live
```

Omit `--live` for a zero-call preflight. The command checks the same archived
E0 inputs and the pinned OpenRouter Luna E2 comparison in
`/private/tmp/memorii-vineyard-replay`. Use `--directory` to point to a copy
of that archive tree. Budget 27 population requests and at most 27 advisory
relationship checks. The two branches start from the same 25 opening inputs.
Each request uses only the current message, its time, reviewed typed mentions
and definitions for their owner types. The field catalogue is fixed in
`belief_worlds/equipment_rental_schema.json`. It contains no instance values.

The private report is `population-live.*/comparison.json`. Compare
`comparison.bound` with the saved assisted control first. Both have the typed
mentions supplied. Count entity metrics as inputs only. Inspect `binding`
and each case for rejected rows. `scalars` measures exact typed property
values with owner, attribution, polarity and modality. Exact source quotes
are counted separately. Neither normalized values nor bound relationships
are committed. `verification` measures relationship losses from the fixed
second call. Scalar proposals receive source binding only.

`graph` contains the provisional opening and two independent continuations,
including source citations and answers to 26 graph-only questions. Twelve
clearance checks include four of those probes and eight separate checks
for unsupported assertions. The extra checks never inflate answer accuracy.
An unexpected affirmative answer on any guarded path fails the clearance
target. `screened_graph`
uses the surviving relationships and the same scalar proposals. An incomplete
opening prevents a complete graph score. The command saves partial coverage
and exits nonzero on missing responses. A complete report describes coverage.
Read `targets` for accuracy and `cost` for attempts, tokens, time and charges.

### Replay schema citations offline

Run from the recovery checkout with the repository Python environment active.

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -B -P -m belief_worlds.population_replay
```

The command uses the saved schema comparison pinned in
`belief_worlds/population_evidence_archive.json` and the original archive
tree. Use `--directory` for a local copy. It has no live mode. Each run writes
a new private `population-evidence.*/comparison.json`. The replay checks all
original bound and screened scores, scalar scores and branch graphs.

Read `retained` for the strict rebind of surviving proposals. Only these
rows preserved the model's complete assertions. The `audit` section counts
source intervals for rejected references. In `cases`, `reference` is the
one-based proposal position before schema filtering. Offsets are half-open
Unicode character ranges in the original source. The pair, attribution and
exact interval flags compare windows against missing reviewed relationships
after construction. None of these flags grants semantic credit.

The `controlled_clipping` section measures a different question. It removes
one participant at the edge of an accepted quote where possible and reruns
the same binder before and after repair. The control retains the original
semantic choices, including mistakes. Use it to test the mechanism, never
as an estimate of live improvement.

### Paired schema evidence comparison

Run from the extraction checkout with the original Vineyard archive tree.
The launcher locates the shared Python environment. It uses
`OPENROUTER_API_KEY` or prompts privately in the terminal.

```sh
bash evals/source_extraction/run_population_pair.sh --live
```

Omit `--live` to preflight both binders and the frozen inputs with zero
calls. The live run uses 27 shared Luna extractions. It checks nonempty
relationship batches separately whenever they differ, with at most 54
verifier calls and no retries. The reviewed schema and typed mentions
are supplied to both arms. The original single-arm runner is unchanged.

The runner prints the unique report path under
`/private/tmp/memorii-vineyard-replay/population-pair-live.*/comparison.json`.
Use `--directory` for a different copy of the archive tree. Private reports
save the complete validated proposal rows, including subsequently rejected
rows, before sending any verifier requests for that source. Keep these
reports local. The report excludes HTTP envelopes and malformed replies.

- Compare `arms.original` with `arms.expanded` on the same fresh replies.
  Each includes the original strict stage scores, scalar scores and both
  graph views. The historical controls remain separate.
- For each message, `shared.reply` holds the typed proposals. Both sides
  reference the same checksum. Apply `shared.edits` by one-based ordinal
  within references or values. `shared.conflicts` identifies skipped
  repairs that would displace accepted rows.
- Inspect `paired.bound` first. Relationship and citation gains and losses
  use zero-based reviewed row positions. `paired.scalars` uses the same
  convention. `paired.screened` excludes missed verifier results.
- Use top-level `cost`, `by_stage` and `attempts` for actual call counts.
  A partial run saves the available data and exits nonzero. A complete
  run means all required observations were available, regardless of score.

### Offline verification, speaker scope and property normalization

Use the extraction checkout, local Stanza assets and original private archive
tree. With the project Python environment active, run

```sh
PYTHONPATH=memorii:evals/source_extraction python3 -B -P -m belief_worlds.population_diagnostics
```

The command accepts `--directory` for the archive tree and `--assets` for
the parser packs. It has no live option. The saved comparison is pinned in
`belief_worlds/population_pair_archive.json`. Keep the new private
`population-semantics.*/comparison.json` local. All measurements use the
original supplied typed mentions and schema.

- Both saved binders, screened projections, original graph snapshots and
  strict scores must reproduce before any experiment.
- `arms.expanded` is the deterministic citation control. Compare `voice`,
  `display` and `combined` before screening. The `changes` lists use zero-based
  reviewed rows. The `edits` ledger indexes surviving bound claims from one.
- `verification.abstention` compares the archived supported subset with
  withholding original claims whose speaker or force is disputed. It cannot
  add claims. Malformed batches remain excluded. The isolated verifier
  requests have no new votes. The per-claim match diagnostics do not
  replace the strict scorer's one-to-one aggregate matching.
- Formatting an existing value can change exact graph answers without
  discovering a new fact.

### Direct model comparison through OpenRouter

Run this from the extraction checkout with the existing Vineyard replay
archives in `/private/tmp/memorii-vineyard-replay`.

```sh
bash evals/source_extraction/run_model_comparison.sh --live
```

Enter the OpenRouter key at the hidden Terminal prompt. If
`OPENROUTER_API_KEY` is exported, the launcher uses it automatically.
Omit `--live` to verify the pinned historical E0 and render both inputs
for all 27 messages without credentials or network requests.

The direct class runs GPT-6 Luna, GPT-6 Sol and Claude Sonnet 5 on each task.

| Task | Information supplied | What to compare |
| --- | --- | --- |
| Current | Message and domain, with the syntax control set to null | Spans, types, directed relationships and evidence |
| E2 | Message and reviewed typed mentions, with no suggested pairs | Directed relationships and evidence given those mentions |

Budget 162 extraction calls and up to 162 separate Luna verification calls.
The verifier sees only the original message and proposed relationships.
Each model uses low reasoning effort for extraction and the same 3,072-token
output cap. The verifier uses effort `none`. OpenRouter has provider fallbacks
disabled and the runner does not retry calls.

The private `models-live.*/comparison.json` report includes `common` scores
for messages all three models completed in each task, `paired` differences
from the new Luna run and `verification` losses. Compare `bound` first, then
`screened`. The E2 entity fields are inputs. Only the current task measures
entity extraction. `by_arm` separates extraction and verification calls,
tokens, latency and reported cost. Missing charges remain unknown. A partial
comparison exits with an error and retains coverage and attempt reasons.

### Direct Luna comparison with Stanza syntax

From the extraction checkout run the following command for the 25 opening
messages and two separate continuations.

```sh
bash evals/source_extraction/run_syntax_comparison.sh --live
```

Omit `--live` to reproduce saved E0 and render all 108 inputs offline.
The live command reads the existing key from the environment or asks for
it privately in Terminal. It uses the archived model and domain, with no
automatic retries. Budget 108 extraction calls and up to 108 independent
verification calls. A source with no bound links skips the verifier.

| Arm | Supplied in addition to the original message and common business description |
| --- | --- |
| control | No parser information |
| E7 | Token offsets, parts of speech, dependency heads and morphological features |
| E8 | Compact groups of predicates and dependent phrases with native grammatical roles |
| E9 | Both views plus likely clause boundaries, auxiliary words, polarity, mood and voice cues |

E0 is an additional historical reference. Compare each treatment with
the fresh control to isolate the effect of syntax. The control and three
treatments share a prompt and use the same direct class, output schema,
source binder, independent verifier and strict scorer. Input order rotates
by message. There is no prior graph or reviewed vocabulary in the requests.

The default directory is `/private/tmp/memorii-vineyard-replay`. The runner
checks the saved E0 receipts and `english-stanza.json` there and loads local
assets from `/private/tmp/memorii-multilingual-assets`. Use `--directory`
and `--assets` for different locations, and `MEMORII_NATIVE_DEPS` for the
local dependencies directory. Each run prints its own private
`syntax-<mode>.<suffix>/comparison.json` path and checkpoints after each
message. Inspect `stages` for scores, `paired` for control comparisons,
`verification` for losses on shared messages, `parser` for syntax and
preparation time, and `by_arm` for provider costs. Missing responses
produce explicit exclusions and an unsuccessful exit. A verifier judgment
never qualifies a fact.

### Offline occurrence, predicate, qualification and restart trials

Run from the extraction checkout with the same saved reports and installed
Stanza assets. This entrypoint has no live option.

```sh
base=/private/tmp/memorii-vineyard-replay
PYTHONPATH="$PWD/memorii:$PWD/evals/source_extraction:$base/native-deps" \
  "$HOME/Code/Memorii/Memorii/.venv/bin/python" -B -P \
  -m belief_worlds.repair_replay --directory "$base" --assets /private/tmp/memorii-multilingual-assets
```

The command creates a new private directory and prints its report path.
`stages.E0` reproduces the saved comparator. `mentions` tests overlapping
occurrences. `selective` also requires a local boundary signal and an
exact, untrimmed model span. `meanings` tests predicate normalization and missing roles.
`combined` runs the latter on selective spans. Each comparison includes
per-message changes under the original strict scorer.

`qualification` contains separate literal role checks on E0 and combined
output. A matching dependency parse cannot authorize a write. The existing
source qualifier retains authority. `recovery.E6` restores the archived
prefix and reconstructs the blocked request. `controlled_flat_replay`
tests a failure and retry on complete saved predictions. This rehearsal
cannot supply an absent response to the history-dependent prompt.
