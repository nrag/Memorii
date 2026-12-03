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
