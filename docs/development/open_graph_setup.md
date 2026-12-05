# Select an open-graph extraction profile

The installed Hermes runtime can load an explicitly selected open-graph profile
for Luna-first extraction and Stanza recovery. Prepare a detector and matched
Stanza and spaCy language packs for each language. Their inventories include
asset hashes, parser structure policies, and analyzer versions. The repository's
`evals/source_extraction/prepare_open_graph_assets.py` can stage an inventory
from files you already have; its input format is described in
`evals/source_extraction/README.md`. It does not download models or install
Python dependencies. Use runtime-compatible dependencies and real distribution
and model asset hashes. If selecting source-mention observations separately,
choose language packs that actually declare and load NER in both analyzers.

After local Level 2 authorization, select the staged assets and an explicit
provider model identity:

```sh
memorii-hermes select-open-graph \
  --hermes-home "$HERMES_HOME" \
  --config /path/to/open-graph-config.json \
  --assets /path/to/prepared-assets \
  --model YOUR_PROVIDER_MODEL_ID \
  --model-release-sha256 YOUR_MODEL_IDENTITY_DIGEST
```

The command verifies configured local asset hashes, stages missing files under
`$HERMES_HOME/memorii/open-graph-assets` without replacing different existing
files, and invokes the same V2 selector used by the installed factory. It
requires a current local authorization and returns the selection digest and
selected languages. Restart the Hermes runtime to load a new selection.

The model identifier and 64-hex identity digest are **operator supplied**.
Memorii does not independently verify a hosted provider's release or model
weights. The evaluator's synthetic model digest is only for evaluation and
must not be represented as provider verification. Supply credentials through
the runtime's normal environment; this setup command neither reads an API key
nor makes a provider call. Change the model by selecting another profile with
an explicit identity; the extractor does not require a fixed model name.

Selecting the base profile does not enable experimental nominal, partial-source,
event-state, mention, syntax, or date capabilities. Those capabilities have
separate configuration and evidence requirements. Selection alone does not
establish extraction accuracy, support every language, or prove live LLM or
agent-level behavior; use the production class and Hermes evaluation runners
for those measurements.
