#!/bin/sh
# Reproduce the bounded, network-disabled profile against the frozen snapshot.
set -eu
source_root=${MEMORII_PROFILE_SOURCE:-/private/tmp/memorii-combined-smoke-candidate}
results=${MEMORII_PROFILE_RESULTS:-/private/tmp/memorii-e2e-timing-reproduction}
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
open=/private/tmp/memorii-open-eval-ner-config.json
sentence=/private/tmp/memorii-model-sentence-eval-policy.json
nominal=/private/tmp/memorii-nominal-eval-config-phrase-v5.json
clause=/private/tmp/memorii-qualified-eval-configs/clause-en-es.json
date=/private/tmp/memorii-qualified-eval-configs/date-en-es-candidate.json
dataset=/private/tmp/memorii-qualified-eval-configs/combined-smoke-labels.jsonl
expected=dac5abc2baf3879ab06696469832343279c5640f32ae9838b05430a0efa3875e
actual=$(python3 "$here/snapshot_digest.py" "$source_root" "$open" "$sentence" "$nominal" "$clause" "$date")
[ "$actual" = "$expected" ] || { echo "Frozen source or configuration differs from the recorded sample" >&2; exit 1; }
mkdir -p "$results"
[ ! -e "$results/timings.jsonl" ] || { echo "Timing output already exists" >&2; exit 1; }
docker run --rm --network none --platform linux/arm64 --cpus 4 --memory 5g \
  -v "$source_root:/repo:ro" -v "$results:/out" -v "$here/profile_one_note.py:/measure_extraction.py:ro" \
  -v "$open:/open-graph-config.json:ro" -v /private/tmp/memorii-nominal-eval-assets:/open-graph-assets:ro \
  -v /private/tmp/memorii-spacy-docker-python:/language-spacy:ro \
  -v /private/tmp/memorii-fasttext-assets/python:/language-fasttext:ro \
  -v /private/tmp/memorii-fasttext-assets/numpy1:/language-numpy:ro \
  -v /private/tmp/memorii-sentence-model/verified:/sentence-assets:ro -v "$sentence:/sentence-policy.json:ro" \
  -v /private/tmp/memorii-sentence-model/python:/sentence-python:ro \
  -v /private/tmp/memorii-model-compatible-python:/sentence-compat:ro -v "$nominal:/nominal-config.json:ro" \
  -v "$clause:/source-clause-config.json:ro" -v "$date:/source-date-config.json:ro" \
  -v "$dataset:/custom-labels.jsonl:ro" -e PYTHONPATH=/language-numpy:/sentence-compat:/language-fasttext:/language-spacy:/sentence-python \
  -e HF_HUB_OFFLINE=1 -e MEMORII_REQUIRE_INSTALLED=1 -e OMP_NUM_THREADS=2 -w /tmp memorii-extraction-eval:local sh -ec '
    cp -a /repo/memorii /tmp/memorii-build
    cp -a /repo/acceptance /tmp/acceptance
    python -m pip install --root-user-action ignore --no-index --no-build-isolation --no-deps /tmp/memorii-build
    python /repo/evals/source_extraction/verify_installed_source.py /tmp/memorii-build/memorii
    exec python -B /measure_extraction.py
  '
