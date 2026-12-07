#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
mkdir -p logs
commit_if_changed() {
  if ! git diff --cached --quiet; then git commit -m "$1"; fi
}
mapfile -t points < <("$py" -c 'import json;print(*json.load(open("BUDGET.json"))["points"],sep="\n")')
"$py" -u study.py train >>logs/train.log 2>&1 &
trainer=$!
for k in "${points[@]:1}"; do
  while ! test -f "artifacts/A-$k/checkpoint.json"; do
    if ! kill -0 "$trainer" 2>/dev/null; then
      wait "$trainer"
      exit 1
    fi
    sleep 10
  done
  if ! git ls-files --error-unmatch "artifacts/A-$k/checkpoint.json" >/dev/null 2>&1; then
    git add --sparse "artifacts/A-$k"
    commit_if_changed "Archive full one-pass state at update $k"
  fi
  git push origin HEAD:research/prose-long-budget
done
wait "$trainer"
"$py" study.py witness
git add --sparse A-LEDGER.jsonl RESUME.json
for f in DISCARDED-*.json; do test ! -f "$f" || git add --sparse "$f"; done
commit_if_changed "Preserve optimizer ledger and independent restart check"
git push origin HEAD:research/prose-long-budget
for k in "${points[@]}"; do
  if ! test -f "EVAL-A-$k.json.gz"; then "$py" study.py score "$k"; fi
  if ! test -f "EVAL-A-$k-independent.json.gz"; then "$py" study.py score "$k" independent; fi
  git add --sparse "EVAL-A-$k.json.gz" "EVAL-A-$k-independent.json.gz" "CROSS-A-$k.json.gz"
  commit_if_changed "Archive raw generation at update $k"
  git push origin HEAD:research/prose-long-budget
done
