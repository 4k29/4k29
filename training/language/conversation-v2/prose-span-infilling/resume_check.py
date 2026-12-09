"""Audit reproducibility across original run and separate-process restart."""
import json
import sys
from study import ROOT,T,common,inputs,runner,update

def main():
    _,batches,selected=inputs()
    k=int(sys.argv[1]) if len(sys.argv)>1 else 1818
    state=runner.git_state('B',k)
    model,opt=runner.restore('B',state)
    original=json.loads((ROOT/'B-LEDGER.jsonl').read_text().splitlines()[k])
    replay=update(model,opt,batches[k],selected[k],k+1)
    keys=('loss','delta','norm','targets','restored','lr','normal_ce','restored_ce')
    result=dict(step=k+1,retained={x:original[x] for x in keys},
         replay={x:replay[x] for x in keys},digest=runner.helpers['digest'](model,opt),
         original_digest=original.get('digest'),threads=T.get_num_threads())
    print(json.dumps(result),flush=True)
    if '--measure' in sys.argv:
        return
    assert result['original_digest']==result['digest'] and result['retained']==result['replay']
    if '--record' in sys.argv:
        common.save(f'RESUME-{k}.json',result)
        common.save('RESUME.json',dict(step=k+1,digest=result['digest'],discarded=1))

if __name__=='__main__':
    main()
