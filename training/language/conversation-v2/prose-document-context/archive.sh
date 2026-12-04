#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=/workspace/gv-venv/bin/python
for step in 897 1347 1794; do
  folder="artifacts/B-$step"
  until test -f "$folder/checkpoint.json"; do
    if ! pgrep -f 'python -u study.py train' >/dev/null; then
      printf 'Training is stopped before %s\n' "$step" >&2
      exit 1
    fi
    sleep 20
  done
  git add --sparse "$folder"
  git commit -m "Archive document-context state at update $step"
  git push origin HEAD:research/prose-document-context
done
until test -f CROSS-B-1794.json.gz; do
  sleep 15
done
"$py" study.py witness
"$py" diagnose.py A 1794 final
"$py" diagnose.py B 1794 final
for step in 0 897 1347 1794; do
  "$py" diagnose.py A "$step"
  if test "$step" != 0; then
    "$py" diagnose.py B "$step"
  fi
done
