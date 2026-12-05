# Graph-first source extraction evaluation

[labels.jsonl](labels.jsonl) contains 50 fictional notes and expected typed
entities and directed relationships. [Graph seeds](graphs.jsonl) were frozen
before independent authors wrote the [English](english.jsonl) and
[Spanish](spanish.jsonl) notes. There are 25 paired scenario groups across
ownership, scope, services and teams, actions, and temporal attachment. Labels
preserve exact mentions, source-local IDs, and relationship citations. This is
a development corpus because the grammar was improved against its failures.

The runner compares `memorii.core.memory_evolution.extract_source_graph`, the
ordinary English rule extractor after the patch, and the prior frozen local
prototype in [extract.py](extract.py). An edge matches semantically when its
predicate and ordered source spans match. The exact score also requires the
annotated citation interval. Entity types and event states are scored
separately. A malformed prototype graph is reported and counted as missed.

## Run locally

Use the project Python environment. The frozen prototype requires spaCy and
two language packages. Install those into an isolated directory for the
comparison. The Memorii source graph API has no parser model or network
dependency.

```sh
nlp_dir="$(mktemp -d)"
uv pip install --python "$(command -v python)" --target "$nlp_dir" \
  'spacy==3.8.14' \
  'https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl' \
  'https://github.com/explosion/spacy-models/releases/download/es_core_news_sm-3.8.0/es_core_news_sm-3.8.0-py3-none-any.whl'
PYTHONPATH="memorii:$nlp_dir" python -W error evals/source_extraction/materialize_graph_labels.py --check
PYTHONPATH="memorii:$nlp_dir" python -W error evals/source_extraction/structured.py \
  --predictions /tmp/memorii-source-extraction-predictions.jsonl
```

## Verified results

These are historical source-interpretation experiments, not scores for the
installed Luna/Stanza runtime or evidence that its graph path is complete.

| Path | Exact entities | Exact relationships | Correct predicate and endpoints | Exact graphs |
| --- | ---: | ---: | ---: | ---: |
| Memorii source graph | 155/160 | 59/76 | 73/76 | 38/50 |
| Patched ordinary English rules | 5/160 | 4/76 | 4/76 | 0/50 |
| Frozen prototype | 35/160 | 12/76 | 18/76 | 1/50 |

The frozen prototype produced its known invalid graph for the inverted Spanish
assignment. The Memorii source graph produced valid graphs for all 50 notes.
It withheld the ownership changes where the corrected subject lacked explicit
project type evidence, and the Spanish invoice issuer edge where its named
issuer lacked explicit organization evidence. Fourteen other relationships
matched their predicate and endpoints with different citation bounds. These
results concern source interpretation. Only supported explicit English
ownership candidates are handed to the existing rule grounding path.

## Parser-backed candidate

The opt-in `extract_parser_source_graph` API consumes named spans and Universal
Dependencies. The offline `run_stanza.py` evaluator supplies Stanza 1.14.0
with the English and Spanish `default_fast` packages and NER enabled.
Dependency roles and language vocabulary attach typed edges. Source offsets
are verified against the original notes.

The local comparison uses the `memorii-stanza-eval:1.14.0` Docker image and
the same frozen corpus. Mount the checkout read-only at `/repo`, mount an empty
results directory at `/out`, set `PYTHONPATH=/repo/memorii:/repo`, and run:

```sh
python -B -u /repo/evals/source_extraction/run_stanza.py \
  --assets /tmp/memorii-assets/stanza --out /out
```

The candidate matched 145 of 160 entities, 56 of 76 directed edges, and 48
exact citations. English matched 30 directed edges and Spanish matched 26.
The existing source-graph frames remain the default with 73 directed edges
on this development corpus.

## Governed Luna and Stanza recovery

### Open-vocabulary production evaluation

Select a V2 profile with explicitly configured detector, Stanza and independent
spaCy assets before running the generic graph evaluation:

```sh
python3 evals/source_extraction/prepare_open_graph_assets.py \
  --spec /absolute/path/to/asset-spec.json \
  --output-assets /absolute/path/to/asset-root \
  --output-config /absolute/path/to/open-graph-config.json

export MEMORII_OPEN_GRAPH_CONFIG=/absolute/path/to/open-graph-config.json
export MEMORII_OPEN_GRAPH_ASSETS=/absolute/path/to/asset-root
export MEMORII_SPACY_PYTHON=/absolute/path/to/docker-compatible-spacy-python
export MEMORII_FASTTEXT_PYTHON=/absolute/path/to/docker-compatible-fasttext-python
export MEMORII_NUMPY1_PYTHON=/absolute/path/to/docker-compatible-numpy-1-python

evals/source_extraction/run_extraction_evals.sh class fallback
evals/source_extraction/run_extraction_evals.sh e2e fallback
evals/source_extraction/run_extraction_evals.sh class live
evals/source_extraction/run_extraction_evals.sh e2e live
```

To evaluate the experimental selected nominal capability in either runner,
add its explicitly configured lexical resources and role model under the same
asset root and provide the production `NominalCapabilityConfigV1` JSON:

```sh
export MEMORII_NOMINAL_CONFIG=/absolute/path/to/nominal-config.json
# Optional if the Docker image or sentence runtime already has its dependencies:
export MEMORII_NOMINAL_PYTHON=/absolute/path/to/docker-compatible-role-model-python
evals/source_extraction/run_extraction_evals.sh class fallback
evals/source_extraction/run_extraction_evals.sh e2e fallback
```

The installed `memorii-hermes nominal-capability-schema` command prints the
config schema. The config supplies resource digests, the model directory
fingerprint, and language-specific parser and scope packs. Assets are checked
and selected through the same local authority as the installed runtime; the
E2E runner also enables its explicit experimental factory switch. The class
runner reports independently qualified proposals and does not write memory.
Class fallback calls Stanza directly and makes zero Luna calls; E2E fallback
exercises the three controlled failed provider attempts before recovery.
Each report identifies the selected configuration. This option does not change
the corpus or enable the capability when omitted.

To include the experimental source-mention path in either open-vocabulary
runner, set `MEMORII_SOURCE_MENTIONS=1`. Both selected language analyzers must
declare and enable NER. The class report scores corroborated source spans; the
Hermes report scores spans returned by the protected reader. Type labels remain
unverified suggestions and are reported separately. The feature is off in the
standard factory, and this option does not establish complete entity coverage.

For a class-only fallback research comparison, `MEMORII_RESEARCH_NER_LABEL_MAP`
may point to a JSON configuration with `schema_version: 1` and a sorted
`language_packs` array. Each pack gives a language and `stanza` and `spacy`
objects containing the selected `analyzer_fingerprint` and a `labels` mapping
from that analyzer's raw tag to an open type suggestion. Both analyzers must
map their tags to the same value; a missing or conflicting mapping stays
unknown. The report records the configuration hash. This changes only
unverified class-level fallback suggestions and does not enable production
mapping or write typed graph entities. The per-case
`research_ner_type_suggestions` list separately reports each mapped analyzer
tag with its analyzer identity and an unverified status, including when the
analyzers disagree. These entries do not change the existing metrics.

To also evaluate experimental token and phrase observations, set
`MEMORII_SOURCE_SYNTAX_CONFIG` to a JSON file containing selected language-pack
data. For example:

```json
{
  "language_packs": [{
    "language": "en",
    "stanza_phrase_head_upos": ["NOUN"],
    "spacy_phrase_head_upos": ["NOUN"],
    "stanza_subtree_relations": ["compound", "det"],
    "shared_token_upos": ["NOUN", "NUM", "PROPN", "VERB"]
  }]
}
```

Keep `MEMORII_SOURCE_MENTIONS=1` enabled and provide the existing open-graph
configuration and assets. Pack names and each inventory must be sorted and
unique. This example illustrates the format; it is not a quality-qualified
default. Syntax scores cover source spans, not validated entity types or event
states.

To evaluate the experimental exact ISO-date path, set
`MEMORII_SOURCE_LITERAL_DATES=1` and point
`MEMORII_SOURCE_LITERAL_DATE_CONFIG` to a V2 role-pack JSON file. The class
and Hermes runners select the same configured capability. Each language pack
contains a `language` and separate `stanza` and `spacy` policies with these
fields: `subject_dependencies`, `date_dependencies`, `subtree_dependencies`,
`allowed_dependencies`, `forbidden_lemmas`, `forbidden_features`, and
`terminal_punctuation`. For example, a narrowly scoped English probe uses:

```json
{
  "language_packs": [{
    "language": "en",
    "stanza": {
      "subject_dependencies": ["nsubj"],
      "date_dependencies": ["obl:unmarked"],
      "subtree_dependencies": ["case", "nmod"],
      "allowed_dependencies": ["case", "nmod", "nsubj", "obl:unmarked", "punct", "root"],
      "forbidden_lemmas": ["if", "never", "no", "not"],
      "forbidden_features": [["Mood", "Cnd"], ["Polarity", "Neg"], ["PronType", "Neg"]],
      "terminal_punctuation": ["."]
    },
    "spacy": {
      "subject_dependencies": ["nsubj"],
      "date_dependencies": ["npadvmod"],
      "subtree_dependencies": ["prep", "punct"],
      "allowed_dependencies": ["npadvmod", "nsubj", "prep", "punct", "root"],
      "forbidden_lemmas": ["if", "never", "no", "not"],
      "forbidden_features": [["Mood", "Cnd"], ["Polarity", "Neg"], ["PronType", "Neg"]],
      "terminal_punctuation": ["."]
    }
  }]
}
```

Inventories must be sorted and unique. This is a probe configuration, not a
general English grammar or a quality-qualified default. The class runner
scores an exact date span only when the selected independent source qualifier
reconstructs evidence for the final proposed fact; other literal values remain
unscored. The Hermes runner scores only scoped-readable facts. Relative and
non-ISO dates are outside this experimental slice. Selecting the option does
not establish that either runner passes the full corpus.

The coordinated-clause experiment accepts `MEMORII_SOURCE_CLAUSE_CONFIG` as
an explicit JSON role-pack file. It has a `language_packs` array; each entry
has `language`, `stanza`, and `spacy`. Each analyzer policy supplies sorted,
unique arrays named `subject_dependencies`, `object_dependencies`,
`argument_dependencies`, `coordination_dependencies`,
`coordinator_dependencies`, `coordinator_lemmas`, `forbidden_lemmas`,
`forbidden_features`, and `terminal_punctuation`. Policy values must reflect
the selected language's actual parser outputs. This experimental path requires
two independently checked, explicit clause roles; it leaves implicit subjects
and uncertain scope unresolved. The E2E option also requires a factory with
the experimental clause capability enabled. A selected config or a successful
class probe does not establish that the installed write/read path or the full
corpus passes.

For the separate noun-to-ISO-date experiment, set
`MEMORII_SOURCE_NOMINAL_DATE_CONFIG` as well as the two ISO-date variables.
Its JSON object contains `language_packs`, each with `language`, `stanza`,
and `spacy`. Each lane uses `NominalDateLanePolicyV1`: a configured
`RelationalNounPatternV1`, scope policy and generic governing lemmas. The
language packs must also be present in the selected open and V2 date profiles.
The class runner evaluates the selected candidate and independent source
qualification. The Hermes runner requires an installed factory that explicitly
enables the separate nominal-date capability and scores protected readback.
Selection does not establish a pass; validate each pack with its actual
analyzers. Relative dates and translation of source relation labels are not
provided by this option.

Set the config and asset-root environment variables to the two output paths
given to the preparation command. The input spec is a JSON object:

```json
{
  "language_model": "/absolute/path/to/lid.176.ftz",
  "language_runtime_version": "0.9.2",
  "minimum_probability_ppm": 500000,
  "minimum_margin_ppm": 150000,
  "stanza_assets": "/absolute/path/to/stanza-assets",
  "stanza_packs": "/absolute/path/to/stanza-packs.json",
  "spacy_runtime": "/absolute/path/to/docker-compatible-spacy-python",
  "spacy_packs": [
    {
      "language": "en",
      "model_directory": "/absolute/path/to/spacy-model",
      "distribution_wheel": "/absolute/path/to/spacy.whl",
      "adapter_version": "1",
      "structure": {
        "subject_dependencies": ["nsubj"],
        "object_dependencies": ["dobj", "obj"],
        "argument_dependencies": ["compound", "det"],
        "terminal_punctuation": ["."]
      }
    }
  ]
}
```

The Stanza pack file is a JSON list whose entries contain a `pack` object in
`OpenGraphStanzaPack` format and an explicit `structure` object. Add one spaCy
entry for each language to evaluate; supply the structural mapping for that
language's actual parser rather than copying this example blindly. Each
distribution wheel must correspond to the Docker-compatible runtime used by
`MEMORII_SPACY_PYTHON`. The preparation command reads the version and computes
the wheel digest from that file, then checks every spaCy runtime file against
the wheel. It does not download models or wheels.

The JSON configuration has `language_model`, `language_runtime_version`,
`minimum_probability_ppm`, `minimum_margin_ppm`, and `language_pairs`. Each
pair supplies `language`, `stanza`, `spacy`, `stanza_structure`, and
`spacy_structure`; their typed formats are `OpenGraphLanguagePair` and
`OpenGraphAsset` in `open_luna_stanza_profile.py`. Paths in the inventories
are relative to the asset root and each file is checked against its declared
SHA-256. Provide the actual analyzer distribution wheel digest when preparing
an inventory; a controlled test placeholder is not release evidence. For a
local Hermes installation, stage those same assets under
`<hermes_home>/memorii/open-graph-assets` and pass the corresponding typed
configuration fields to `select_local_open_graph_profile_v2` after local
authorization.

The detector reads the input text and selects among configured packs; the
dataset's language labels are used only to group scores. Class fallback calls
Stanza and the independent qualifier directly without Luna calls. Hermes
fallback exercises three controlled failures with networking disabled. Live
runs request the key using hidden terminal input and use the configured model.
Class results are qualified proposals, not committed memory. Hermes results
separately show normalized proposal scores, actual attempts, committed claim
counts, and scoped readback. A relationship is scored from scoped readback
using its source-verified endpoint offsets. For older responses without offsets,
the scorer only accepts endpoint text that occurs uniquely in the citation.
The diagnostic `independent_exact_citation_matches` ignores endpoint spans but
still requires the expected predicate, polarity, commitment, attribution and
exact citation. It is not a count of matching citation text alone.
Hermes evaluates each note in a fresh process to release parser memory, writes
the cumulative report after each note, and records a failed case explicitly.
For a killed case, its durable dispatch journal records starts; a started
dispatch is an upper bound on calls that may have reached the provider. When
the count is uncertain the report gives lower and upper bounds instead of an
exact call count. `all_cases_attempted` is separate from `complete`, and
failed cases are counted explicitly. The default isolated-case timeout is
600 seconds; set `MEMORII_EXTRACTION_CASE_TIMEOUT` to change it when using
the wrapper, or pass `--case-timeout` to the E2E Python runner.
When invoking either Python runner directly, supply `--open-profile-config`
for V2. The historical project profile requires an explicit `--project-profile`.

To evaluate the optional model-backed sentence preparation in both paths,
provide a local asset directory containing `model/` and `tokenizer/`, a
Docker-compatible Python directory containing the sentence-model runtime, and
a JSON decision policy. For example, the policy can contain:

```json
{
  "split_threshold_ppm": 500000,
  "uncertainty_floor_ppm": 25000,
  "max_parent_characters": 4096,
  "max_sentence_characters": 2048
}
```

Set `MEMORII_SENTENCE_ASSETS`, `MEMORII_SENTENCE_POLICY`, and
`MEMORII_SENTENCE_PYTHON` to their absolute paths before invoking either
command. The runner copies the explicit assets into its temporary Hermes
home, enrolls the production sentence capability, and records the policy
digest in the report. It uses local files only. Direct Python invocations
accept `--sentence-assets` and `--sentence-policy` together. An uncertain
sentence decision stays unresolved; selecting this model does not by itself
establish relationship or event extraction quality.

For the E2E runner, set `MEMORII_PARTIAL_SOURCES=1` to select the
experimental partial-source path, or pass `--partial-sources` to the E2E
Python runner. The sentence assets and policy must also be selected. The
report records this choice as `partial_sources_selected`. The class runner
does not currently select partial preparation, so its behavior can differ
from an E2E run using this flag. One installed mixed-child checkpoint has
verified a supported child, an unresolved sibling, scoped readback and
reopen. Automatic retry after changing a language pack is not implemented;
the partial-source path remains disabled by default.

When the sentence runtime needs a separate NumPy-compatible SciPy and pandas
overlay, set `MEMORII_SENTENCE_COMPAT_PYTHON` to that Docker-compatible
directory. It is placed ahead of the sentence runtime on Python's import
path. The sentence and language packages must use compatible dependencies.

The production qualifier remains incomplete for general relationship meaning,
direction, and event states. The optional nominal and event-state capabilities
are experimental and are not enabled by the standard installed factory. A
successful individual example does not establish general extraction quality.

### Legacy project-assertion evaluation

The explicit `project-live` and `project-fallback` modes select the older
project-assertion profile. Plain `live` and `fallback` select the open graph
profile described above.
They offer two evaluation levels on the same 50 frozen examples.
Class-level evaluation calls the installed Luna transport or Stanza recovery
class directly, followed by the production proposal normalizer. It uses a
test fixture to construct the typed input and does not start Hermes or write
memory. End-to-end evaluation sends the notes through the installed Hermes
entrypoint, normalization and writer in isolated stores. Both report entities,
directed relationships, exact citations, provider attempts, and results by
language. The end-to-end report also counts committed claims and records
production failures for individual examples.

```sh
evals/source_extraction/run_extraction_evals.sh class project-fallback
evals/source_extraction/run_extraction_evals.sh class project-live
evals/source_extraction/run_extraction_evals.sh e2e project-fallback
evals/source_extraction/run_extraction_evals.sh e2e project-live
```

Both fallback runs use real pinned Stanza models with network access disabled.
The class-level fallback calls Stanza directly. The end-to-end fallback uses
three controlled 503 responses to reach the production fallback. The
legacy project class-level live run makes one Luna dispatch per note. The end-to-end live
run uses the production retry and fallback behavior. Both live runs ask for
the API key using hidden terminal input. Each command prints its results path.
An optional final argument selects an existing or new results directory.
To select a different configured model, set `MEMORII_EXTRACTION_MODEL` in the
environment before invoking either runner. It defaults to `gpt-6-luna`.
The chosen model is bound to the evaluation profile and recorded in the report.
To evaluate the selected experimental source-event state capability, set
`MEMORII_EVENT_STATE_CONFIG` to a JSON file before running either open-profile
command. It must contain `language_packs`, an ordered list of objects with a
`language` and separate `stanza` and `spacy` policies. Each policy supplies
`event_pos`, `allowed_dependencies`, `forbidden_lemmas`, `forbidden_features`,
`terminal_punctuation`, and optionally `roles` and `states`, using the typed
`EventLanePolicy` format. Analyzer identities are obtained from the selected
open profile, not from the config or the labeled dataset. A state pattern
requires an explicit source marker and an operator-supplied meaning.
The class report scores the selected source-event candidate; the E2E report
scores only states returned by the protected installed read after publication.
Both compare exact event spans to the unchanged labels. The current event span
is the root token, so it will not match a longer labeled event phrase. Past or
future tense alone does not create a state.
Set `MEMORII_EVENT_FACTS=1` together with `MEMORII_EVENT_STATE_CONFIG` to
evaluate the separate event-to-participant relationship path. Class results
are independently qualified proposals; Hermes results use protected graph
readback. The Hermes option requires an installed factory with the explicit
event-fact capability enabled. Event state remains a source observation and
does not create native execution state.
To include the experimental source-bound named-mention path, set
`MEMORII_SOURCE_MENTIONS=1` for either open-profile runner. Both selected
analyzers must have NER enabled. The class report scores corroborated source
spans from selected proposals; the E2E report scores only mentions returned by
the protected installed reader. The report separately labels proposed entity
types as unverified suggestions. These results do not establish common-noun,
event or time extraction, and do not count suggested types as validated facts.
To evaluate a separate labeled JSONL file without replacing the frozen corpus,
set `MEMORII_EXTRACTION_DATASET` to its path and
`MEMORII_EXTRACTION_DATASET_SHA256` to its SHA-256 before invoking the wrapper.
The runner verifies the digest and reports it. Dataset labels are used only
for scoring and are never passed to the production extractor.
The wrapper builds a reusable Docker image from the existing
`memorii-stanza-eval:1.14.0` image when needed, and installs the current
checkout as a wheel inside the container. No packages are installed on the
host.

The legacy project-profile commands above use the narrower project assertion
path. Open-profile results and their protected readback are reported separately.
All 50 examples remain in the denominator unless an explicit diagnostic limit
or alternate dataset is supplied.

Run the recovery evaluator against the same 50 frozen labels. It scripts
three retryable Luna SDK failures per admitted request and runs the verified
English Stanza models. The report includes SDK dispatches, supported scope,
directed edge matches, exact citations, and per-note abstentions for both
languages.

```sh
docker run --rm --network none --cpus 2 --memory 4g \
  --mount "type=bind,source=$(pwd),target=/repo,readonly" \
  --mount "type=bind,source=$results_dir,target=/out" \
  -w /repo/memorii -e PYTHONPATH=/repo/memorii:/repo \
  memorii-stanza-eval:1.14.0 sh -ec '
    cp -R /repo/memorii /tmp/memorii-eval
    rm -rf /tmp/memorii-eval/build
    python -m pip install --root-user-action ignore --no-index --no-build-isolation --no-deps /tmp/memorii-eval
    python -B -W error /repo/evals/source_extraction/run_luna_stanza_recovery.py \
      --assets /tmp/memorii-assets/stanza --out /out
  '
```

Set `results_dir` to an existing absolute directory before running the command.
The evaluator writes `luna-stanza-recovery.json`. Its provider transport is
controlled and its output records candidate quality. The installed
`test_installed_luna_stanza_governed_write` integration test covers active
memory publication and scoped readback against the same staged Stanza assets.
