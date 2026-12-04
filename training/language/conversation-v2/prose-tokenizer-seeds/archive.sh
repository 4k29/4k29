#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
py=/workspace/gv-venv/bin/python
prefix=training/language/conversation-v2/prose-tokenizer-seeds
for arm in B C A; do
 for k in 897 1347 1794; do
  folder="artifacts/$arm-$k"
  while [[ ! -f "$folder/checkpoint.json" ]]; do sleep 15; done
  if ! git cat-file -e "HEAD:$prefix/$folder/checkpoint.json" 2>/dev/null; then
   git add --sparse "$folder"
   git commit -m "Preserve new-seed ${arm} state at update ${k}"
   git push origin HEAD
  fi
 done
 while [[ ! -f "CROSS-$arm-1794.json.gz" ]]; do sleep 10; done
 [[ -f "RESUME-$arm.json" ]] || "$py" study.py witness "$arm"
done
for arm in A B C; do
 [[ -f "EVAL-$arm-1794-independent.json.gz" ]] || "$py" study.py terminal "$arm"
done
"$py" probe.py
