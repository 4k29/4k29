#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
for arm in A B; do
  "$py" -u setup_study.py train "$arm"
  git add --sparse "artifacts/$arm-"* "$arm-LEDGER.jsonl" "EVAL-$arm-"*.gz "CROSS-$arm-"*.gz
  git commit -m "Archive complete $arm discourse learning run"
  git push origin HEAD:research/prose-discourse
  "$py" setup_study.py witness "$arm"
  git add --sparse "RESUME-$arm.json"
  git commit -m "Verify $arm resume from Git"
  git push origin HEAD:research/prose-discourse
done
for arm in A B; do
  "$py" setup_study.py final "$arm"
done
git add --sparse EVAL-*-independent.json.gz
git commit -m "Preserve independent greedy evaluation outputs"
git push origin HEAD:research/prose-discourse
