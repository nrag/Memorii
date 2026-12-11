#!/bin/sh
set -eu

# The prior two-analyzer runner is archived under history and is not active.
level="${1:-}"
mode="${2:-}"
case "$level:$mode" in
  direct:live|direct:replay|class:candidate|class:live|class:fallback|e2e:live|e2e:fallback) ;;
  *) echo "Usage: $0 {direct live|replay | class candidate|live|fallback | e2e live|fallback} [results-directory]" >&2; exit 2 ;;
esac
workflow="${4:-${MEMORII_EXTRACTION_WORKFLOW:-one-call}}"
case "$level:$workflow" in
  direct:replay-standing-baseline) ;;
  direct:compare-uncertain-events|direct:replay-uncertain-events) ;;
  *:one-call|direct:standing-one-call|direct:two-step|direct:compare|direct:compare-hybrid|direct:compare-prompt-order|direct:compare-entity-typing|direct:compare-few-shot|direct:compare-prompt-quality|direct:compare-relationship-closure|direct:compare-coordinated-extraction|direct:compare-event-integrity|direct:compare-event-spans|direct:compare-event-evidence|direct:compare-target-citations|direct:compare-target-evidence|direct:compare-relationship-examples|direct:compare-event-anchors-and-standing|direct:compare-repeated-event-binding|direct:compare-assignment-and-typing|direct:compare-planned-graphs-and-type-specificity|direct:compare-planned-assignments|direct:compare-english-assignment-edits|direct:replay-standing|direct:replay-hybrid|direct:replay-prompt-quality|direct:replay-relationship-closure|direct:replay-coordinated-extraction|direct:replay-event-integrity|direct:replay-event-spans|direct:replay-event-evidence|direct:replay-target-citations|direct:replay-target-evidence|direct:replay-relationship-examples|direct:replay-event-anchors-and-standing|direct:replay-repeated-event-binding|direct:replay-assignment-and-typing|direct:replay-planned-graphs-and-type-specificity|direct:replay-planned-assignments|direct:replay-english-assignment-edits|direct:compare-mentions|direct:compare-assertions) ;;
  *) echo "Unknown workflow: $workflow" >&2; exit 2 ;;
esac
case "$mode:$workflow" in
  replay:replay-standing-baseline) ;;
  replay:replay-uncertain-events) ;;
  replay:replay-standing|replay:replay-hybrid|replay:replay-prompt-quality|replay:replay-relationship-closure|replay:replay-coordinated-extraction|replay:replay-event-integrity|replay:replay-event-spans|replay:replay-event-evidence|replay:replay-target-citations|replay:replay-target-evidence|replay:replay-relationship-examples|replay:replay-event-anchors-and-standing|replay:replay-repeated-event-binding|replay:replay-assignment-and-typing|replay:replay-planned-graphs-and-type-specificity|replay:replay-planned-assignments|replay:replay-english-assignment-edits) ;;
  replay:*) echo "Use a supported replay workflow with direct replay" >&2; exit 2 ;;
  *:replay-*) echo "$workflow requires direct replay" >&2; exit 2 ;;
esac
if [ "$workflow" = replay-hybrid ] && [ -z "${MEMORII_LUNA_ONE_CALL_REPORT:-}" ]; then
  echo "Set MEMORII_LUNA_ONE_CALL_REPORT to the saved one-call report" >&2; exit 2
fi
baseline="${MEMORII_EXTRACTION_BASELINE:-current}"
case "$level:$baseline" in
  *:current|direct:persona) ;;
  *) echo "Use current or persona. The persona baseline requires direct live." >&2; exit 2 ;;
esac
case "${MEMORII_EXTRACTION_DATASET:-original}" in
  original) eval_corpus=/labels/labels.jsonl ;;
  challenge-v1)
    if [ "$level" = e2e ] || [ "$mode" = candidate ]; then
      echo "challenge-v1 is available for direct live, class live, or class fallback" >&2; exit 2
    fi
    eval_corpus=/labels/challenge-v1/labels.jsonl ;;
  workflow-comparison-v1)
    if [ "$level" != direct ]; then
      echo "workflow-comparison-v1 requires direct live" >&2; exit 2
    fi
    eval_corpus=/labels/workflow-comparison-v1/labels.jsonl ;;
  entity-typing-v1)
    if [ "$level" != direct ]; then
      echo "entity-typing-v1 requires direct live" >&2; exit 2
    fi
    eval_corpus=/labels/entity-typing-v1/labels.jsonl ;;
  few-shot-holdout-v1)
    if [ "$level" != direct ]; then
      echo "few-shot-holdout-v1 requires direct live" >&2; exit 2
    fi
    eval_corpus=/labels/few-shot-holdout-v1/labels.jsonl ;;
  prompt-quality-holdout-v1)
    if [ "$level" != direct ]; then
      echo "prompt-quality-holdout-v1 requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/prompt-quality-holdout-v1/labels.jsonl ;;
  relationship-closure-holdout-v1)
    if [ "$level" != direct ]; then
      echo "relationship-closure-holdout-v1 requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/relationship-closure-holdout-v1/labels.jsonl ;;
  coordinated-extraction-holdout-v1)
    if [ "$level" != direct ]; then
      echo "coordinated-extraction-holdout-v1 requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/coordinated-extraction-holdout-v1/labels.jsonl ;;
  event-integrity-validation-v1|event-integrity-test-v1)
    if [ "$level" != direct ]; then
      echo "The event integrity validation and test corpora require a direct workflow" >&2; exit 2
    fi
    case "$MEMORII_EXTRACTION_DATASET" in
      event-integrity-validation-v1) eval_corpus=/labels/event-integrity-v1/validation.labels.jsonl ;;
      event-integrity-test-v1) eval_corpus=/labels/event-integrity-v1/test.labels.jsonl ;;
    esac ;;
  assignment-typing-validation-v1)
    if [ "$level" != direct ]; then
      echo "The assignment and typing corpus requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/assignment-typing-validation-v1/labels.jsonl ;;
  english-assignment-validation-v1)
    if [ "$level" != direct ]; then
      echo "English assignment validation requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/english-assignment-validation-v1/labels.jsonl ;;
  standing-stanza-validation-v1|standing-stanza-validation-v2)
    if [ "$level" != direct ]; then
      echo "Standing Stanza validation requires a direct workflow" >&2; exit 2
    fi
    eval_corpus="/labels/$MEMORII_EXTRACTION_DATASET/labels.jsonl" ;;
  uncertain-event-validation-v1)
    if [ "$level" != direct ]; then
      echo "Uncertain-event validation requires direct evaluation" >&2; exit 2
    fi
    eval_corpus=/labels/uncertain-event-validation-v1/labels.jsonl ;;
  planned-assignment-validation-v1)
    if [ "$level" != direct ]; then
      echo "Planned-assignment validation requires a direct workflow" >&2; exit 2
    fi
    eval_corpus=/labels/planned-assignment-validation-v1/labels.jsonl ;;
  planned-target-smoke-v1)
    if [ "$level:$mode:$workflow:$baseline" != direct:live:one-call:current ]; then
      echo "Planned-target smoke requires the current direct one-call Luna class" >&2; exit 2
    fi
    eval_corpus=/labels/planned-target-smoke-v1/labels.jsonl ;;
  stage-isolation-v1)
    if [ "$level" != direct ]; then
      echo "stage-isolation-v1 requires direct live" >&2; exit 2
    fi
    eval_corpus=/labels/stage-isolation-v1/labels.jsonl ;;
  *) echo "Unknown MEMORII_EXTRACTION_DATASET" >&2; exit 2 ;;
esac
case "$workflow:${MEMORII_EXTRACTION_DATASET:-original}" in
  compare-uncertain-events:uncertain-event-validation-v1|replay-uncertain-events:uncertain-event-validation-v1) ;;
  compare-uncertain-events:*|replay-uncertain-events:*|*:uncertain-event-validation-v1)
    echo "The uncertain-event comparison requires its dedicated direct workflow and frozen validation corpus" >&2; exit 2 ;;
  standing-one-call:standing-stanza-validation-v[12]|replay-standing-baseline:standing-stanza-validation-v[12]) ;;
  replay-standing-baseline:*|*:standing-stanza-validation-v[12])
    echo "The standing Stanza baseline requires its dedicated direct validation workflow and corpus" >&2; exit 2 ;;
  compare-english-assignment-edits:english-assignment-validation-v1|replay-english-assignment-edits:english-assignment-validation-v1) ;;
  compare-english-assignment-edits:*|replay-english-assignment-edits:*)
    echo "The English example comparison requires its frozen validation corpus" >&2; exit 2 ;;
  compare-planned-assignments:planned-assignment-validation-v1|replay-planned-assignments:planned-assignment-validation-v1) ;;
  compare-planned-assignments:*|replay-planned-assignments:*)
    echo "The planned-assignment comparison requires its frozen validation corpus" >&2; exit 2 ;;
  compare-assignment-and-typing:event-integrity-validation-v1|compare-assignment-and-typing:assignment-typing-validation-v1|replay-assignment-and-typing:event-integrity-validation-v1|replay-assignment-and-typing:assignment-typing-validation-v1|compare-planned-graphs-and-type-specificity:event-integrity-validation-v1|compare-planned-graphs-and-type-specificity:assignment-typing-validation-v1|replay-planned-graphs-and-type-specificity:event-integrity-validation-v1|replay-planned-graphs-and-type-specificity:assignment-typing-validation-v1) ;;
  compare-assignment-and-typing:*|replay-assignment-and-typing:*|compare-planned-graphs-and-type-specificity:*|replay-planned-graphs-and-type-specificity:*)
    echo "The assignment and typing comparison requires a validation split" >&2; exit 2 ;;
esac
if [ "$level" != direct ]; then
  for name in MEMORII_STANZA_CANDIDATE_CONFIG MEMORII_STANZA_ASSETS MEMORII_FASTTEXT_PYTHON MEMORII_NUMPY1_PYTHON; do
    eval 'value=${'"$name"':-}'
    if [ -z "$value" ]; then echo "Set $name for the experimental Stanza candidate evaluation" >&2; exit 2; fi
  done
fi
if [ "$workflow" = compare-hybrid ] || [ "$mode" = replay ]; then
  for name in MEMORII_STANZA_CANDIDATE_CONFIG MEMORII_STANZA_ASSETS; do
    eval 'value=${'"$name"':-}'
    if [ -z "$value" ]; then echo "Set $name for the Luna + Stanza evaluation" >&2; exit 2; fi
  done
fi
repo_dir="$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)"
if [ -n "${3:-}" ]; then
  mkdir -p "$3"
  results_dir="$(CDPATH= cd -- "$3" && pwd)"
else
  results_dir="$(mktemp -d "${TMPDIR:-/tmp}/memorii-stanza-candidate.XXXXXX")"
fi
citation_replay_output=
case "$level:$mode:$workflow" in
  direct:live:standing-one-call) set -- direct-standing.json ;;
  direct:live:compare) set -- direct-one-call.json direct-two-step.json direct-comparison.json ;;
  direct:live:compare-hybrid) set -- direct-one-call.json direct-two-step.json direct-luna-stanza.json direct-hybrid-comparison.json ;;
  direct:live:compare-prompt-order) set -- direct-prompt-original.json direct-prompt-reordered.json direct-prompt-order.json ;;
  direct:live:compare-entity-typing) set -- direct-entity-typing-original.json direct-entity-typing-candidate.json direct-entity-typing.json ;;
  direct:live:compare-few-shot) set -- direct-few-shot-original.json direct-few-shot-candidate.json direct-few-shot.json ;;
  direct:live:compare-event-anchors-and-standing)
    set -- direct-event-anchors-and-standing-original.json direct-event-anchors-and-standing-anchors.json \
      direct-event-anchors-and-standing-standing.json direct-event-anchors-and-standing.json ;;
  direct:live:compare-assignment-and-typing)
    set -- direct-assignment-and-typing-original.json direct-assignment-and-typing-assignment.json \
      direct-assignment-and-typing-typing.json direct-assignment-and-typing.json ;;
  direct:live:compare-planned-graphs-and-type-specificity)
    set -- direct-planned-graphs-and-type-specificity-original.json direct-planned-graphs-and-type-specificity-assignment.json \
      direct-planned-graphs-and-type-specificity-typing.json direct-planned-graphs-and-type-specificity.json ;;
  direct:live:compare-english-assignment-edits)
    set -- direct-english-assignment-edits-original.json direct-english-assignment-edits-planned.json \
      direct-english-assignment-edits-citation.json direct-english-assignment-edits-acceptance.json \
      direct-english-assignment-edits.json ;;
  direct:live:compare-uncertain-events)
    set -- direct-uncertain-events-original.json direct-uncertain-events-candidate.json direct-uncertain-events.json ;;
  direct:live:compare-prompt-quality)
    set -- direct-prompt-quality-original.json direct-prompt-quality-typing.json direct-prompt-quality-relationships.json direct-prompt-quality.json ;;
  direct:live:compare-relationship-closure|direct:live:compare-coordinated-extraction|direct:live:compare-event-integrity|direct:live:compare-event-spans|direct:live:compare-event-evidence|direct:live:compare-target-citations|direct:live:compare-target-evidence|direct:live:compare-relationship-examples|direct:live:compare-repeated-event-binding|direct:live:compare-planned-assignments)
    comparison=${workflow#compare-}
    set -- "direct-$comparison-original.json" "direct-$comparison-candidate.json" "direct-$comparison.json" ;;
  direct:replay:replay-hybrid) set -- direct-luna-stanza.json ;;
  direct:replay:replay-standing|direct:replay:replay-standing-baseline)
    if [ ! -f "$results_dir/direct-standing.json" ]; then
      echo "Run standing-one-call in this results directory first." >&2; exit 2
    fi
    case "$workflow" in
      replay-standing-baseline) citation_replay_output=direct-standing-stanza-baseline.json ;;
      replay-standing) citation_replay_output=direct-standing-stanza-punctuation.json ;;
    esac
    set -- "$citation_replay_output" ;;
  direct:replay:replay-uncertain-events)
    if [ ! -f "$results_dir/direct-uncertain-events.json" ]; then
      echo "Run compare-uncertain-events in this results directory first." >&2; exit 2
    fi
    citation_replay_output=direct-uncertain-events-stanza.json
    set -- "$citation_replay_output" ;;
  direct:replay:replay-prompt-quality|direct:replay:replay-relationship-closure|direct:replay:replay-coordinated-extraction|direct:replay:replay-event-integrity|direct:replay:replay-event-spans|direct:replay:replay-event-evidence|direct:replay:replay-target-citations|direct:replay:replay-target-evidence|direct:replay:replay-relationship-examples|direct:replay:replay-event-anchors-and-standing|direct:replay:replay-repeated-event-binding|direct:replay:replay-assignment-and-typing|direct:replay:replay-planned-graphs-and-type-specificity|direct:replay:replay-planned-assignments|direct:replay:replay-english-assignment-edits)
    comparison=${workflow#replay-}
    if [ ! -f "$results_dir/direct-$comparison.json" ]; then
      echo "Run compare-$comparison in this results directory first." >&2; exit 2
    fi
    case "${MEMORII_STANZA_TRIM_PUNCTUATION:-0}" in
      0) citation_suffix= ;;
      1) citation_suffix=-punctuation ;;
      *) echo "MEMORII_STANZA_TRIM_PUNCTUATION must be 0 or 1" >&2; exit 2 ;;
    esac
    case "${MEMORII_STANZA_TRIM_TARGETS:-0}" in
      0) ;;
      1) citation_suffix=$citation_suffix-targets ;;
      *) echo "MEMORII_STANZA_TRIM_TARGETS must be 0 or 1" >&2; exit 2 ;;
    esac
    citation_replay_output="direct-$comparison-stanza$citation_suffix.json"
    set -- "$citation_replay_output" ;;
  direct:live:compare-mentions) set -- direct-mentions.json ;;
  direct:live:compare-assertions)
    if [ ! -f "$results_dir/direct-mentions.json" ]; then
      echo "Run compare-mentions in this results directory before compare-assertions." >&2; exit 2
    fi
    set -- direct-assertions.json ;;
  class:candidate:*) set -- cases.jsonl summary.json ;;
  *) set -- "$level-$mode.json" ;;
esac
for output in "$@"; do
  if [ -e "$results_dir/$output" ]; then
    echo "Candidate results already exist in $results_dir" >&2; exit 2
  fi
done
if [ "$mode" = live ] && [ -z "${OPENAI_API_KEY:-}" ]; then
  echo "Set OPENAI_API_KEY privately in your shell for live evaluation" >&2; exit 2
fi
if [ "$level" = e2e ] && [ "$mode" = live ] && [ -z "${MEMORII_EXTRACTION_MODEL_RELEASE_SHA256:-}" ]; then
  echo "Set MEMORII_EXTRACTION_MODEL_RELEASE_SHA256 to the operator-supplied model identity digest" >&2; exit 2
fi
if ! docker image inspect memorii-extraction-stanza-only:local >/dev/null 2>&1; then
  docker build --network none -f "$repo_dir/evals/source_extraction/Dockerfile.stanza-only" \
    -t memorii-extraction-stanza-only:local "$repo_dir/evals/source_extraction"
fi
if [ "$mode" = live ]; then
  set -- -e OPENAI_API_KEY -e MEMORII_EXTRACTION_MODEL
  if [ "$level" = e2e ]; then
    set -- "$@" -e MEMORII_EXTRACTION_MODEL_RELEASE_SHA256
  fi
else
  set -- --network none
fi
if [ "$level" != direct ]; then
  set -- "$@" \
    --mount "type=bind,source=$MEMORII_STANZA_CANDIDATE_CONFIG,target=/config.json,readonly" \
    --mount "type=bind,source=$MEMORII_STANZA_ASSETS,target=/assets,readonly" \
    --mount "type=bind,source=$MEMORII_FASTTEXT_PYTHON,target=/fasttext-python,readonly" \
    --mount "type=bind,source=$MEMORII_NUMPY1_PYTHON,target=/numpy1,readonly" \
    -e PYTHONPATH=/numpy1:/fasttext-python -e OMP_NUM_THREADS=2
fi
if [ "$workflow" = compare-hybrid ] || [ "$mode" = replay ]; then
  set -- "$@" --mount "type=bind,source=$MEMORII_STANZA_CANDIDATE_CONFIG,target=/config.json,readonly" \
    --mount "type=bind,source=$MEMORII_STANZA_ASSETS,target=/assets,readonly" -e OMP_NUM_THREADS=2
fi
if [ "$workflow" = replay-hybrid ]; then
  set -- "$@" --mount "type=bind,source=$MEMORII_LUNA_ONE_CALL_REPORT,target=/one-call.json,readonly"
fi
echo "Running unverified $level candidate evaluation ($mode), workflow=$workflow; results: $results_dir"
docker run --rm "$@" --cpus 2 --memory 6g \
  --mount "type=bind,source=$repo_dir,target=/repo,readonly" \
  --mount "type=bind,source=$repo_dir/evals/source_extraction,target=/labels,readonly" \
  --mount "type=bind,source=$results_dir,target=/out" \
  -e "MEMORII_CLASS_EVAL_MODE=$mode" \
  -e "MEMORII_EVAL_DIRECT_WORKFLOW=$workflow" \
  -e "MEMORII_EVAL_DIRECT_BASELINE=$baseline" \
  -e MEMORII_EXTRACTION_CATALOGUE_VARIANT -e MEMORII_STANZA_TRIM_PUNCTUATION \
  -e MEMORII_STANZA_TRIM_TARGETS -e "MEMORII_CITATION_REPLAY_OUTPUT=$citation_replay_output" \
  -e "MEMORII_EVAL_LEVEL=$level" -e "MEMORII_EVAL_CORPUS=$eval_corpus" -e MEMORII_EXTRACTION_LIMIT \
  -w /tmp memorii-extraction-stanza-only:local sh -ec '
    cp -a /repo/memorii /tmp/memorii-build
    rm -rf /tmp/memorii-build/build
    python -m pip install --no-index --no-build-isolation --no-deps /tmp/memorii-build
    python /repo/evals/source_extraction/verify_installed_source.py /tmp/memorii-build/memorii
    if [ "$MEMORII_EVAL_LEVEL" = direct ]; then
      set --
      if [ -n "${MEMORII_EXTRACTION_LIMIT:-}" ]; then
        set -- --limit "$MEMORII_EXTRACTION_LIMIT"
      fi
      output=/out/direct-live.json
      case "$MEMORII_EVAL_DIRECT_WORKFLOW" in
        standing-one-call) output=/out/direct-standing.json ;;
        replay-standing|replay-standing-baseline)
          set -- --trim-scope --trim-punctuation
          if [ "$MEMORII_EVAL_DIRECT_WORKFLOW" = replay-standing-baseline ]; then
            set -- "$@" --standing-stanza-baseline
          fi
          exec python -u /repo/evals/source_extraction/luna_stanza_citation_replay.py \
            --report /out/direct-standing.json --corpus "$MEMORII_EVAL_CORPUS" \
            --stanza-config /config.json --stanza-assets /assets \
            --output "/out/$MEMORII_CITATION_REPLAY_OUTPUT" "$@" ;;
        replay-uncertain-events)
          exec python -u /repo/evals/source_extraction/luna_stanza_citation_replay.py \
            --comparison-dir /out --comparison-workflow compare-uncertain-events \
            --corpus "$MEMORII_EVAL_CORPUS" --stanza-config /config.json \
            --stanza-assets /assets --output "/out/$MEMORII_CITATION_REPLAY_OUTPUT" ;;
        replay-prompt-quality|replay-relationship-closure|replay-coordinated-extraction|replay-event-integrity|replay-event-spans|replay-event-evidence|replay-target-citations|replay-target-evidence|replay-relationship-examples|replay-event-anchors-and-standing|replay-repeated-event-binding|replay-assignment-and-typing|replay-planned-graphs-and-type-specificity|replay-planned-assignments|replay-english-assignment-edits)
          comparison=${MEMORII_EVAL_DIRECT_WORKFLOW#replay-}
          set --
          if [ "${MEMORII_STANZA_TRIM_PUNCTUATION:-0}" = 1 ]; then
            set -- "$@" --trim-punctuation
          fi
          if [ "${MEMORII_STANZA_TRIM_TARGETS:-0}" = 1 ]; then
            set -- "$@" --trim-targets
          fi
          exec python -u /repo/evals/source_extraction/luna_stanza_citation_replay.py \
            --comparison-dir /out --comparison-workflow "compare-$comparison" \
            --corpus "$MEMORII_EVAL_CORPUS" --stanza-config /config.json \
            --stanza-assets /assets --trim-scope --output "/out/$MEMORII_CITATION_REPLAY_OUTPUT" "$@" ;;
        compare-hybrid)
          set -- "$@" --stanza-config /config.json --stanza-assets /assets ;;
        replay-hybrid)
          output=/out/direct-luna-stanza.json
          set -- "$@" --stanza-config /config.json --stanza-assets /assets --one-call-report /one-call.json ;;
        compare-mentions) output=/out/direct-mentions.json ;;
        compare-assertions)
          output=/out/direct-assertions.json
          set -- "$@" --mention-report /out/direct-mentions.json \
            --catalogue-variant "${MEMORII_EXTRACTION_CATALOGUE_VARIANT:-candidate}" ;;
      esac
      exec python -u /repo/evals/source_extraction/luna_direct_class_evals.py \
        --corpus "$MEMORII_EVAL_CORPUS" --workflow "$MEMORII_EVAL_DIRECT_WORKFLOW" \
        --baseline "$MEMORII_EVAL_DIRECT_BASELINE" --output "$output" "$@"
    fi
    if [ "$MEMORII_EVAL_LEVEL" = e2e ]; then
      set --
      if [ -n "${MEMORII_EXTRACTION_LIMIT:-}" ]; then
        set -- "$@" --limit "$MEMORII_EXTRACTION_LIMIT"
      fi
      exec python -u /repo/evals/source_extraction/stanza_runtime_e2e_evals.py \
        --mode "$MEMORII_CLASS_EVAL_MODE" --config /config.json --assets /assets \
        --corpus /labels/labels.jsonl --output "/out/e2e-$MEMORII_CLASS_EVAL_MODE.json" "$@"
    fi
    if [ "$MEMORII_CLASS_EVAL_MODE" = candidate ]; then
      exec python -u /repo/evals/source_extraction/run_stanza_candidate_evals.py
    fi
    set --
    if [ -n "${MEMORII_EXTRACTION_LIMIT:-}" ]; then
      set -- "$@" --limit "$MEMORII_EXTRACTION_LIMIT"
    fi
    exec python -u /repo/evals/source_extraction/stanza_runtime_class_evals.py \
      --mode "$MEMORII_CLASS_EVAL_MODE" --config /config.json --assets /assets \
      --corpus "$MEMORII_EVAL_CORPUS" --output "/out/class-$MEMORII_CLASS_EVAL_MODE.json" "$@"
  '
