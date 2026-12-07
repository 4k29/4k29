#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
for k in 0 454 909 1818 3258 3634; do
  if [[ $k != 0 ]]; then
    until git cat-file -e "HEAD:training/language/conversation-v2/prose-depth-6m/artifacts/B-$k/checkpoint.json"; do sleep 30; done
  fi
  if ! test -f "EVAL-B-$k.json.gz"; then "$py" study.py score B "$k"; fi
done
