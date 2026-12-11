#!/bin/sh
set -eu

backend="${1:-}"
case "$backend" in
  live|fallback) shift ;;
  *) echo "Usage: $0 live|fallback [output-directory] [runner flags]" >&2; exit 2 ;;
esac

eval_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
repo_dir=$(CDPATH='' cd -- "$eval_dir/../.." && pwd -P)
config="${MEMORII_STANZA_CANDIDATE_CONFIG:-/private/tmp/memorii-qualified-eval-configs/stanza-only-profile.json}"
assets="${MEMORII_STANZA_ASSETS:-/private/tmp/memorii-eval-open-assets-verified}"
results="${1:-/private/tmp/memorii-belief-world-results}"
if [ "$#" -gt 0 ]; then
  shift
fi
if [ ! -f "$config" ] || [ ! -d "$assets" ]; then
  echo "Set MEMORII_STANZA_CANDIDATE_CONFIG and MEMORII_STANZA_ASSETS to the local Stanza files." >&2
  exit 2
fi
mkdir -p -- "$results"
results=$(CDPATH='' cd -- "$results" && pwd -P)
echo "World results: $results/$backend.json"

set -- -e OMP_NUM_THREADS=2 -e PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,source=$repo_dir,target=/repo,readonly" \
  --mount "type=bind,source=$config,target=/config.json,readonly" \
  --mount "type=bind,source=$assets,target=/assets,readonly" \
  --mount "type=bind,source=$results,target=/out" \
  --entrypoint sh memorii-extraction-stanza-only:local -ec '
    mkdir -p /tmp/belief-world-build
    cp -a /repo/memorii /repo/acceptance /tmp/belief-world-build/
    rm -rf /tmp/belief-world-build/memorii/build
    python -m pip install --quiet --root-user-action ignore --no-index --no-build-isolation --no-deps \
      /tmp/belief-world-build/memorii
    python /repo/evals/source_extraction/verify_installed_source.py /tmp/belief-world-build/memorii/memorii
    backend=$1
    shift
    exec python -u /repo/evals/source_extraction/run_belief_world_evals.py "$@" \
      --backend "$backend" --config /config.json --assets /assets --output "/out/$backend.json"
  ' sh "$backend" "$@"

if [ "$backend" = live ]; then
  set -- --network bridge -e OPENAI_API_KEY -e MEMORII_EXTRACTION_MODEL "$@"
  if [ -t 0 ] && [ -t 1 ]; then
    set -- -it "$@"
  fi
else
  set -- --network none "$@"
fi
exec docker run --rm --pull never --cpus 2 --memory 6g "$@"
