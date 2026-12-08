#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
mkdir -p logs
mapfile -t points < <("$py" study.py points)
commit() {
  if ! git diff --cached --quiet; then git commit -m "$1"; fi
  git push origin HEAD:research/prose-depth-6m
}
"$py" -u study.py train >>logs/train.log 2>&1 &
pid=$!
for k in "${points[@]}"; do
  f="artifacts/B-$k/checkpoint.json"
  until test -f "$f"; do
    if ! kill -0 "$pid" 2>/dev/null; then wait "$pid"; exit 1; fi
    sleep 10
  done
  git add --sparse "artifacts/B-$k"
  commit "Archive complete 14-layer model at update $k"
done
wait "$pid"
"$py" study.py witness
git add --sparse B-LEDGER.jsonl RESUME.json
for f in DISCARDED-*.json; do test ! -f "$f" || git add --sparse "$f"; done
commit "Preserve full optimizer ledger and cross-process restart proof"
for k in 0 "${points[@]}"; do
  if ! test -f "EVAL-B-$k.json.gz"; then "$py" study.py score B "$k"; fi
  if ! test -f "EVAL-B-$k-independent.json.gz"; then "$py" study.py score B "$k" independent; fi
  git add --sparse EVAL-B-"$k"*.json.gz CROSS-B-"$k".json.gz
  if test "$k" != 3258; then
    if ! test -f "EVAL-A-$k-independent.json.gz"; then "$py" study.py score A "$k" independent; fi
    git add --sparse "EVAL-A-$k-independent.json.gz"
  fi
  commit "Archive matched generation at update $k"
done
