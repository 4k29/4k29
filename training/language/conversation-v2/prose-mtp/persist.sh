#!/bin/bash
set -eu
cd "$(dirname "$0")"
for k in 454 909 1818 3005 3634 5476; do
  until test -s "GRAD-$k.json"; do
    if grep -q Traceback train.log; then exit 1; fi
    sleep 20
  done
  git add "artifacts/B-$k" "GRAD-$k.json" LEDGER.json
  if ! git diff --cached --quiet; then git commit -m "Save full MTP state at update $k"; fi
  git push
done
