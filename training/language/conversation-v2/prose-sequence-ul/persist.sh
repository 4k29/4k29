set -eu
for arm in A B; do
  for k in 91 181 272 364; do
    until grep -q "saved $arm $k" train.log; do
      if grep -q Traceback train.log; then exit 1; fi
      sleep 5
    done
    git add --sparse "artifacts/$arm-$k" "$arm-ledger.json"
    git commit -m "Archive $arm continuation at update $k"
  done
done
