#!/bin/bash
# Start a fresh Metal process every five histories to bound device graph caches.
set -eu
if [ "$#" -ne 2 ]; then
  echo "Supply the corpus and private work directories." >&2
  exit 2
fi
data=$1
work=$2
python_bin=${PYTHON_BIN:-python3}
n=0
while [ "$n" -lt 500 ] && [ -f "$work/device/$(printf 'rank-%03d.json' "$n")" ]; do
  n=$((n+1))
done
while [ "$n" -lt 500 ]; do
  n=$((n+5))
  if [ "$n" -gt 500 ]; then n=500; fi
  "$python_bin" -B -u -m longmem_transfer.device_search "$data" "$work" --limit "$n"
done
if [ ! -f "$work/device/ranking.json" ]; then
  "$python_bin" -B -u -m longmem_transfer.device_search "$data" "$work"
fi
"$python_bin" -B -m longmem_transfer.measure "$data" "$work/device" "$work/search-results.json"
