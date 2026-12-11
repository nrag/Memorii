#!/bin/sh
set -eu

eval_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
repo_dir=$(CDPATH='' cd -- "$eval_dir/../.." && pwd -P)

export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
export PYTHONPATH="$repo_dir/memorii:$eval_dir${PYTHONPATH:+:$PYTHONPATH}"

exec "${MEMORII_PYTHON:-python3}" -u "$eval_dir/run_belief_world_evals.py" "$@"
