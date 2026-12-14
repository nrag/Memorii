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
deps=${MEMORII_NATIVE_DEPS:-/private/tmp/memorii-vineyard-replay/native-deps}
export PYTHONPATH="$root/memorii:$root/evals/source_extraction:$deps"
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-2}
exec "$python_bin" -B -P -m belief_worlds.syntax_comparison "$@"
