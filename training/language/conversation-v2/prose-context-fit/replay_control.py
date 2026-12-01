"""Reconstruct the unsaved 25% control solely to measure the new contrast panel."""
from fit import *

def main():
    sched,aux=inputs()
    m,o=start()
    record=[json.loads(r) for r in (PARENT/'A-LEDGER.jsonl').read_text().splitlines()]
    witness=[]
    for i,item in enumerate(sched[:96]):
        actual=previous.update(m,o,item,'A')
        keys=('step','targets','loss','norm','delta','lr','nonpad','shape','by_group')
        assert all(actual[k]==record[i][k] for k in keys),i
        witness.append({k:actual[k] for k in keys})
    assert int(next(iter(o.state.values()))['step'])==3031
    matches(m,load(ROOT/'MONITOR.json'),'A-3031')
    save(ROOT/'CONTROL-REPLAY.json',dict(step=3031,discarded=96,digest=ratio['digest'](m,o),updates=witness))

if __name__=='__main__':main()
