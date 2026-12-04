"""Check immutable inputs, loss mask, original ledgers, and restored states."""
import hashlib
import json
from study import ROOT,PARENT,common,runner,inputs,verify_schedule
from diagnose import load

SEEDS=ROOT.parent/'prose-tokenizer-seeds'

def ledger(folder,arm):
    return [json.loads(line) for line in (folder/f'{arm}-LEDGER.jsonl').read_text().splitlines()]

def main():
    verify_schedule()
    budget,schedule=inputs()
    a,b=ledger(SEEDS,'A'),ledger(ROOT,'B')
    assert len(a)==len(b)==len(schedule)==1794
    shape=bytearray()
    for x,y,item in zip(a,b,schedule,strict=True):
        for key in ('targets','step','lr','byte_count','cumulative'):
            assert x[key]==y[key],(key,y['step'])
        assert y['targets']==sum(len(r[3])-1 for r in item['rows'])
        assert y['byte_count']==item['bytes']
        shape.extend(str((y['targets'],y['nonpad'],y['raw_positions'],y['length'])).encode()+b'\n')
    for k in (897,1347,1794):
        state=runner.git_state('B',k)
        assert state['ledger']==b[:k]
        assert state['cursor']==state['optimizer_step']==k
        assert {int(s['step']) for s in state['optimizer']['state'].values()}=={k}
        assert state['config']==runner.CONFIG and state['tokenizer_sha']==budget['tokenizers'][0]
        assert state['plan_sha']==common.sha((ROOT/'PLAN.json').read_bytes())
        load('A',k)
    n=budget['points'][2]
    witness=common.read(ROOT/'RESUME-B.json')
    assert witness['digest']==b[n]['digest'] and witness['step']==n+1
    def compact(log):
        return dict(teacher=sum(x['targets'] for x in log), input=sum(x['nonpad'] for x in log),
                    padded=sum(x['raw_positions']-x['nonpad'] for x in log),
                    masked_input=sum(x['nonpad']-x['targets'] for x in log))
    common.save('MASK_VERIFICATION.json',dict(A=compact(a),B=compact(b),B_batch_shape_sha=hashlib.sha256(shape).hexdigest()))
    print('Exact target/order and LR alignment; both A and B recovered from Git; resume digest matches.')

if __name__=='__main__':
    main()
