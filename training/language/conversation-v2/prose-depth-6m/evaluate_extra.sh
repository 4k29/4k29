#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
until test -f RESUME.json; do sleep 15; done
for k in 0 454 909 1818 3258 3634 5476; do
  if [[ $k != 3258 ]]; then
    if ! test -f "EVAL-B-$k-regression-independent.json.gz"; then "$py" diagnostics.py "$k"; fi
  fi
done
until test -f EVAL-A-5476-independent.json.gz; do sleep 15; done
"$py" diagnostics.py
