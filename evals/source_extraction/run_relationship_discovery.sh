#!/bin/bash
set +x
set -euo pipefail
umask 077
profile=catalogue
if [[ ${1:-} == --guidance ]]; then
  profile=guidance
  shift
elif [[ ${1:-} == --grounded ]]; then
  profile=grounded
  shift
elif [[ ${1:-} == --experiments ]]; then
  profile=experiments
  shift
fi
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --check ) ]]; then
  echo "Usage: bash run_relationship_discovery.sh [--guidance | --experiments | --grounded] [--check]" >&2
  exit 2
fi
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
export PYTHONPATH="memorii:evals/source_extraction${PYTHONPATH:+:$PYTHONPATH}"
python=${PYTHON:-python3}
assets=${STANZA_ASSETS:?Set STANZA_ASSETS to the local model directory}
config=${STANZA_CONFIG:?Set STANZA_CONFIG to the Stanza pack configuration}
root=${REPORT_ROOT:-${TMPDIR:-/tmp}}
[[ -d "$assets" && -s "$config" && -w "$root" && -d "$root" ]] || {
  echo "Check the local model files, configuration and output directory." >&2
  exit 2
}
"$python" -W error - "$config" "$assets" <<'PY'
import os
import sys
from importlib.util import find_spec
from pathlib import Path

from belief_worlds.discovery_session import implementation_digest, prompt_identities
from belief_worlds.producer import _local_analyzer

if not all(find_spec(dep) is not None for dep in ("openai", "stanza", "torch")):
    raise SystemExit("Missing provider SDK or local analyzer.")
if os.getenv("TRIAL_DIGEST", implementation_digest()) != implementation_digest():
    raise SystemExit("Code differs from the verified direct experiment.")
prompt_identities()
analyzer, _ = _local_analyzer(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]), "en")
analyzer.extract(text="Check local analysis.", language="en")
PY
if [[ ${1:-} == --check ]]; then
  echo "Offline preflight passed."
  exit 0
fi
if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  read -rs -p 'OpenAI API key (hidden)  ' OPENAI_API_KEY
  printf '\n'
  [[ -n "$OPENAI_API_KEY" ]] || exit 2
  export OPENAI_API_KEY
fi
reports=$(mktemp -d "$root/direct-relations.XXXXXXXX")
echo "Reports in $reports"
result=0
echo "Running $profile with one direct extraction per message and independent reviews."
if [[ $profile == guidance ]]; then
  echo "Comparing retained mentions, guided links and semantic refinement against the shared control."
elif [[ $profile == grounded ]]; then
  echo "Keeping A+B and recovery. Reviewing missing pairs and building a local candidate graph."
elif [[ $profile == experiments ]]; then
  echo "Comparing recovery, entity typing and propositions against one shared A+B catalogue."
fi
"$python" -W error evals/source_extraction/run_belief_world_evals.py \
  --world vineyard --extract-only --backend live --discovery "$profile" --allow-prior-schema \
  --config "$config" --assets "$assets" --output "$reports/$profile.json" || result=$?
if [[ $result -gt 1 || ! -s "$reports/$profile.json" ]]; then
  echo "Extraction stopped before a complete report was available." >&2
  exit 2
fi
if [[ $result -eq 1 ]]; then
  echo "Independent graph or evidence checks failed. Collecting the comparison." >&2
fi
echo "Checking the verifier with positive and false claims in English and Spanish"
"$python" -W error -m belief_worlds.context_controls > "$reports/controls.tmp"
mv "$reports/controls.tmp" "$reports/controls.json"
unset OPENAI_API_KEY
"$python" -W error -m belief_worlds.relationship_comparison "$reports" > "$reports/comparison.tmp"
mv "$reports/comparison.tmp" "$reports/comparison.json"
echo "Comparison saved to $reports/comparison.json"
if [[ $profile == grounded && $result -eq 0 ]]; then
  "$python" -W error -m belief_worlds.candidate_replay "$reports" --allow-local-processing \
    --output "$reports/candidates.json"
fi
exit "$result"
