#!/bin/sh
set -eu
mode="${1:-}"
case "$mode" in
  live|fallback) ;;
  *) echo "Usage: $0 live|fallback [results-directory]" >&2; exit 2 ;;
esac
eval_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
repo_dir=$(CDPATH='' cd -- "$eval_dir/../.." && pwd -P)
config="${MEMORII_STANZA_CANDIDATE_CONFIG:-/private/tmp/memorii-qualified-eval-configs/stanza-only-profile.json}"
assets="${MEMORII_STANZA_ASSETS:-/private/tmp/memorii-eval-open-assets-verified}"
results="${2:-/private/tmp/memorii-belief-direct-results}"
if [ ! -f "$config" ] || [ ! -d "$assets" ]; then
  echo "Set MEMORII_STANZA_CANDIDATE_CONFIG and MEMORII_STANZA_ASSETS to the local Stanza files." >&2
  exit 2
fi
mkdir -p -- "$results"
results=$(CDPATH='' cd -- "$results" && pwd -P)
echo "Bilingual read-only direct-class results: $results/direct-$mode.json"

set -- --rm --cpus 2 --memory 6g
if [ "$mode" = live ]; then
  set -- "$@" -e OPENAI_API_KEY -e MEMORII_EXTRACTION_MODEL
  if [ -t 0 ] && [ -t 1 ]; then
    set -- "$@" -it
  fi
else
  set -- "$@" --network none
fi
exec docker run "$@" \
  --mount "type=bind,source=$repo_dir,target=/repo,readonly" \
  --mount "type=bind,source=$config,target=/config.json,readonly" \
  --mount "type=bind,source=$assets,target=/assets,readonly" \
  --mount "type=bind,source=$results,target=/out" \
  -e "MEMORII_BELIEF_EVAL_MODE=$mode" -e OMP_NUM_THREADS=2 -w /tmp \
  memorii-extraction-stanza-only:local sh -ec '
    mkdir -p /tmp/belief-build
    cp -a /repo/memorii /repo/acceptance /tmp/belief-build/
    rm -rf /tmp/belief-build/memorii/build
    python -m pip install --quiet --root-user-action ignore --no-index --no-build-isolation --no-deps /tmp/belief-build/memorii
    python /repo/evals/source_extraction/verify_installed_source.py /tmp/belief-build/memorii/memorii
    exec python -u /repo/evals/source_extraction/run_belief_extractor_evals.py "$MEMORII_BELIEF_EVAL_MODE" \
      --config /config.json --assets /assets --output "/out/direct-$MEMORII_BELIEF_EVAL_MODE.json"
  '
