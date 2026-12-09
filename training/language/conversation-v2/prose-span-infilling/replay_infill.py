"""Replay an update with both losses and verify the retained numeric receipt."""
import json
import sys
from study import ROOT, common, inputs, runner, update

def main():
    _,batches,spans=inputs()
    k=454
    model,opt=runner.restore('B',runner.git_state('B',k))
    record=update(model,opt,batches[k],spans[k],k+1)
    retained=json.loads((ROOT/'B-LEDGER.jsonl').read_text().splitlines()[k])
    keys=('step','targets','normal','restored','normal_ce','restored_ce','loss','norm','clip','delta','lr')
    assert record['restored']>0 and all(record[key]==retained[key] for key in keys)
    evidence=dict(receipt={key:record[key] for key in keys},digest=runner.helpers['digest'](model,opt))
    if '--record' in sys.argv:
        common.save('INFILL_REPLAY.json',evidence)
    else:
        assert evidence==common.read(ROOT/'INFILL_REPLAY.json')
    print(evidence['digest'])

if __name__=='__main__':
    main()
