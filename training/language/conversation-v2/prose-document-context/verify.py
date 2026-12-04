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
    docs=common.read(PARENT/'TRAIN.json.gz')
    _,pieces,_=runner.tokenizer('A')
    by_window={(ident,offset):tok for item in schedule for ident,offset,_,tok,_ in item['rows']}
    for ident,offset,prefix,count in common.read(ROOT/'CONTEXT.json.gz'):
        assert docs[ident]['source']!='stair' and all(t>=6 for t in prefix)
        data=docs[ident]['text'].encode()
        raw=b''.join(pieces[t] for t in prefix)
        assert len(raw)<=offset and data[offset-len(raw):offset]==raw
        assert 0<count<len(by_window[ident,offset]) and count+len(prefix)<=257
    a,b=ledger(SEEDS,'A'),ledger(ROOT,'B')
    assert len(a)==len(b)==len(schedule)==1794
    ignored={'seconds','cpu','rss_kib'}
    for path in ROOT.glob('DISCARDED-B-*.json'):
        for row in common.read(path):
            assert all(v==b[row['step']-1][k] for k,v in row.items() if k not in ignored)
    base_a=common.read(SEEDS/'EVAL-A-0.json.gz')
    base_b=common.read(ROOT/'EVAL-B-0.json.gz')
    assert len(base_a)==len(base_b)==73
    for left,right in zip(base_a,base_b,strict=True):
        assert {k:v for k,v in left.items() if k!='seconds'}=={k:v for k,v in right.items() if k!='seconds'}
    assert common.read(SEEDS/'CROSS-A-0.json.gz')==common.read(ROOT/'CROSS-B-0.json.gz')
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
    for suffix in ('','-independent'):
        folder=ROOT if suffix else SEEDS
        left=common.read(folder/f'EVAL-A-1794{suffix}.json.gz')
        right=common.read(ROOT/f'EVAL-B-1794{suffix}.json.gz')
        for ra,rb in zip(left,right,strict=True):
            for key in ('id','prefix_bytes','gold_bytes','prefix','target'):
                assert ra[key]==rb[key]
            for row in (ra,rb):
                assert b''.join(pieces[t] for t in row['tokens']).hex()==row['rawBytesHex']
    fixed_a=common.read(ROOT/'DIAG-A-1794-independent.json.gz')
    fixed_b=common.read(ROOT/'DIAG-B-1794-independent.json.gz')
    assert len(fixed_a)==39
    for ra,rb in zip(fixed_a,fixed_b,strict=True):
        assert {k:v for k,v in ra.items() if k!='profiles'}=={k:v for k,v in rb.items() if k!='profiles'}
    n=budget['points'][2]
    witness=common.read(ROOT/'RESUME-B.json')
    assert witness['digest']==b[n]['digest'] and witness['step']==n+1
    def compact(log):
        return dict(teacher=sum(x['targets'] for x in log), input=sum(x['nonpad'] for x in log),
                    padded=sum(x['raw_positions']-x['nonpad'] for x in log),
                    masked_input=sum(x['nonpad']-x['targets'] for x in log),
                    attention_pair_proxy=sum(x['raw_positions']*x['length'] for x in log))
    common.save('MASK_VERIFICATION.json',dict(A=compact(a),B=compact(b),B_batch_shape_sha=hashlib.sha256(shape).hexdigest(),initial_cases=73,initial_crossed_pairs=18))
    print('Exact target/order and LR alignment; both A and B recovered from Git; resume digest matches.')

if __name__=='__main__':
    main()
