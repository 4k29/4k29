set -eu
for k in 454 909 1818 3634 5476 3005; do
    target=history-$k.json.gz
    if [ "$k" = 3005 ]; then target=B-3005.json.gz; fi
    until [ -s "$target" ]; do
        if grep -q Traceback eval.log; then exit 1; fi
        sleep 30
    done
    git add -- *.json.gz
    if [ -d samples ]; then git add samples; fi
    git commit -m "Persist frozen evaluation through $k"
    git push
done
