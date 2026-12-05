# Selecting a local sentence model

Model-backed source segmentation is optional. It requires an already selected
open graph V2 profile and its local language assets, as well as the
`source-sentence-model` extra. It does not download models or choose language
packs for the operator. Stage the SaT model files and tokenizer files in two
directories under `<hermes-home>/memorii/open-graph-assets`; these must be real
directories containing regular files, not symlinks. The model directory must
contain `config.json` and `model.safetensors`; the tokenizer directory must
contain `tokenizer.json` and `tokenizer_config.json`.

The extra pins the Linux Python 3.12 dependency combination used in local
testing, including NumPy 1.26 for compatibility with fastText. Other Python and
platform combinations have not been qualified; resolve them in a separate
environment rather than changing the pins underneath an existing selection.

Select the staged assets using their relative directory names and explicit
thresholds and limits, for example:

```sh
memorii-hermes select-model-sentence \
  --hermes-home "$HERMES_HOME" \
  --model-directory sentence-model --tokenizer-directory sentence-tokenizer \
  --split-threshold-ppm 500000 --uncertainty-floor-ppm 25000 \
  --max-parent-characters 4096 --max-sentence-characters 2048
```

The example thresholds were used in a small local feasibility experiment;
they are not a general multilingual quality guarantee. Selection records hashes
of all staged files, installed runtime versions and the current open graph
profile. It writes a separate local sidecar. An asset or runtime change makes
that selection unavailable until it is explicitly selected again. A boundary
in the uncertainty band is withheld for later processing rather than being
treated as a confirmed sentence boundary. See the semantic ingestion design
for source provenance and replay behavior.

Selecting a profile also copies its selected detector, language-pack, sentence
model, and tokenizer assets into an installation-local history directory.
Changing an open graph selection first checks that the previous sentence
selection is available for archival. Stage new asset versions under new
relative paths so the old files are still available when selection changes.
Historical source-bound replay is not yet connected to this archive; retaining
the files alone does not complete or resume earlier source operations.
