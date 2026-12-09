#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
until ! kill -0 "$1" 2>/dev/null; do sleep 15; done
if [[ ! -f RESUME.json ]]; then
    count=$(wc -l <B-LEDGER.jsonl)
    test "$count" -eq 5476
    "$py" shared_tokenizer.py resume_check.py 1818 --record
    git add --sparse B-LEDGER.jsonl RESUME.json RESUME-1818.json
    git commit -m 'Record optimizer ledger and exact separate-process resume'
    git push origin HEAD:research/prose-span-infilling
fi
bash execute.sh
