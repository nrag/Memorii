#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
shared=$(dirname "$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)")
python_bin=${PYTHON:-"$shared/.venv/bin/python"}
if [[ ! -x "$python_bin" && -z "${PYTHON:-}" ]]; then
    python_bin=python3
fi
export PYTHONPATH="$root/memorii:$root/evals/source_extraction"
exec "$python_bin" -B -P -m belief_worlds.participant_comparison "$@"
