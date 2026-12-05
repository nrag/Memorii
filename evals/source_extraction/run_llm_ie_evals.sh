#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: sh $0 results-directory" >&2
  exit 2
fi
if [ -z "${OPENAI_API_KEY:-}" ]; then
  echo "Set OPENAI_API_KEY privately in your shell for the live llm-ie comparison" >&2
  exit 2
fi

eval_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_dir=$(CDPATH= cd -- "$eval_dir/../.." && pwd)
mkdir -p "$1"
results_dir=$(CDPATH= cd -- "$1" && pwd)
if [ -e "$results_dir/llm-ie-comparison.json" ]; then
  echo "Result already exists in $results_dir" >&2
  exit 2
fi

image=memorii-llm-ie-eval:1.4.3
if ! docker image inspect "$image" >/dev/null 2>&1; then
  if ! docker image inspect memorii-extraction-stanza-only:local >/dev/null 2>&1; then
    docker build --network none -f "$eval_dir/Dockerfile.stanza-only" \
      -t memorii-extraction-stanza-only:local "$eval_dir"
  fi
  docker build -f "$eval_dir/Dockerfile.llm-ie" -t "$image" "$eval_dir"
fi

printf 'Running llm-ie whole-document revision on 16 notes; results: %s\n' "$results_dir"
docker run --rm --cpus 2 --memory 6g -e OPENAI_API_KEY -e MEMORII_EXTRACTION_MODEL \
  -e PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,source=$repo_dir,target=/repo,readonly" \
  --mount "type=bind,source=$results_dir,target=/out" \
  -w /tmp "$image" sh -ec '
    cp -a /repo/memorii /tmp/memorii-build
    rm -rf /tmp/memorii-build/build
    python -m pip install --no-index --no-build-isolation --no-deps /tmp/memorii-build
    python /repo/evals/source_extraction/verify_installed_source.py /tmp/memorii-build/memorii
    exec python -u /repo/evals/source_extraction/luna_llm_ie_evals.py \
      --corpus /repo/evals/source_extraction/few-shot-holdout-v1/labels.jsonl \
      --output /out/llm-ie-comparison.json
  '
