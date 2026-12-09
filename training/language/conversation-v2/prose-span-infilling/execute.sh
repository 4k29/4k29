#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
py=${PYTHON:-/workspace/gv-venv/bin/python}
mkdir -p logs
mapfile -t points < <("$py" shared_tokenizer.py study.py points)
save() {
    git add --sparse -- "$@"
    if ! git diff --cached --quiet; then git commit -m "$message"; fi
    for attempt in 1 2 3; do
        if git push origin HEAD:research/prose-span-infilling; then return; fi
        sleep 15
    done
    return 1
}
if [[ ${1:-} != evaluate-only && ! -f RESUME.json ]]; then
    "$py" -u study.py train >>logs/train.log 2>&1 &
    pid=$!
    for k in "${points[@]}"; do
        until test -f "artifacts/B-$k/checkpoint.json"; do
            if ! kill -0 "$pid" 2>/dev/null; then wait "$pid"; exit 1; fi
            sleep 12
        done
        message="Archive complete infilling checkpoint at update $k" save "artifacts/B-$k"
    done
    wait "$pid"
    "$py" shared_tokenizer.py resume_check.py 1818 --record
    shopt -s nullglob
    message='Record optimizer ledger and exact separate-process resume' save B-LEDGER.jsonl RESUME.json RESUME-1818.json DISCARDED-*.json
fi
for k in 5476 0 "${points[@]}"; do
    if [[ $k == 5476 && -f HISTORY-5476-5476.json.gz ]]; then continue; fi
    "$py" shared_tokenizer.py evaluate.py B "$k"
    message="Save B model outputs at update $k" save EVAL-B-"$k".json.gz EVAL-B-"$k"-*.json.gz \
        CROSS-B-"$k".json.gz RESTORE-B-"$k".json.gz CONTEXT-B-"$k".json.gz
    case "$k" in
        0|454|909|1818|3634|5476)
            "$py" shared_tokenizer.py evaluate.py A "$k"
            if [[ ! -f HISTORY-$k-$k.json.gz ]]; then
                "$py" shared_tokenizer.py evaluate.py history "$k" "$k"
            fi
            message="Save A and shared-history evidence at update $k" save EVAL-A-"$k"-independent.json.gz \
                RESTORE-A-"$k".json.gz CONTEXT-A-"$k".json.gz HISTORY-"$k"-"$k".json.gz
            ;;
    esac
done
message='Save gradient diagnostics' save GRAD-B-*.json
touch logs/inference-complete
