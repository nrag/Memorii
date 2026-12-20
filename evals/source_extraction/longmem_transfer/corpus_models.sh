#!/usr/bin/env bash
# Offline model worker for a previously loaded local database.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
database=${1:?Expected isolated PostgreSQL container name}
shift
exec docker run --rm -i --pull=never --network "container:$database" \
  --read-only --cpus=8 --tmpfs /tmp -e HOME=/tmp -e HF_HUB_OFFLINE=1 \
  -e OMP_NUM_THREADS=8 -e OPENBLAS_NUM_THREADS=1 \
  -v memorii-search-checkpoints:/models:ro \
  -v "$root/../pg_search:/app/pg_search:ro" \
  -v "$root/../evidence_reading/pg/worker.py:/app/worker.py:ro" \
  -v "$root/full_worker.py:/app/full_worker.py:ro" \
  -v "$root/../../../memorii/memorii/core/retrieval/conversation_ranking.py:/app/conversation_ranking.py:ro" \
  -v "$root/corpus_worker.py:/app/corpus_worker.py:ro" \
  memorii-pg-search:cpu python -B -u /app/corpus_worker.py "$@"
