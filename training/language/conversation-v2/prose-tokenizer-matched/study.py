"""C arm, using the fixed PR #139 raw-byte schedule and evaluator."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent / 'prose-tokenizer'
sys.path.insert(0,str(PARENT))
import common
import run as runner
from new_tokenizer import BYTE, WORD

# Rebind the inherited output root before using any writer. The inherited
# experiment-local slot B represents the newly trained C in this study.
common.ROOT = runner.ROOT = ROOT

def load_tokenizer(slot):
    if slot != 'B':
        raise ValueError('Only the local C model may be trained or written')
    raw = (ROOT/'TOKENIZER-C.json').read_bytes()
    spec = common.read(ROOT/'TOKENIZER-C.json')
    pieces = [bytes.fromhex(p) for p in spec['bytes']]
    return lambda text: WORD.apply_rules([6+n for n in text.encode()],spec['merges']), pieces, common.sha(raw)

runner.tokenizer = load_tokenizer

def model_batch(slot,item):
    if slot != 'B':
        raise ValueError(slot)
    # Repeat the preceding token only as a conditioning input. Each original
    # teacher is still scored once, in the identical raw batch and order.
    rows=[r[4][i:i+257] for r in item['rows'] for i in range(0,len(r[4])-1,256)]
    return runner.helpers['make_batch'](rows)

runner.batch = model_batch

def prepare():
    index=common.read(PARENT/'VOCAB_INDEX.json')
    wanted={row['id']:row for row in index}
    texts={}
    for row in common.source():
        if row['id'] in wanted:
            raw=row['text'].encode()
            assert common.sha(raw)==wanted[row['id']]['sha']
            assert len(raw)==wanted[row['id']]['bytes']
            texts[row['id']]=row['text']
    assert texts.keys()==wanted.keys() and len(wanted)==len(index)
    spec=BYTE.fit_fast([texts[row['id']] for row in index], merges=3735, max_piece_bytes=18)
    spec['specials']=common.read(common.BASE/'data/tokenizer.json')['specials']
    assert len(spec['bytes'])==3997
    common.save('TOKENIZER-C.json',spec)
    enc,pieces,digest=load_tokenizer('B')
    old=common.read(PARENT/'SCHEDULE.json.gz')
    train=common.read(PARENT/'TRAIN.json.gz')
    counts=Counter()
    cursors={}
    overflow=[]
    for batch in old:
        for row in batch['rows']:
            key,start,size,a,b=row
            body=train[key]['text'].encode()[start:start+size]
            assert start==cursors.get(key,0)
            cursors[key]=start+size
            ts=enc(body.decode())
            assert b''.join(pieces[t] for t in ts)==body
            assert (a[-1]==2)==(b[-1]==2)
            ts=[1]+ts+([2] if a[-1]==2 else [])
            if len(ts)>257:
                overflow.append(dict(id=key,offset=start,teachers=len(ts)-1))
            counts[train[key]['source']]+=len(ts)-1
            row[4]=ts
    assert all(cursors[k]==len(v['text'].encode()) for k,v in train.items())
    dev=common.read(PARENT/'DEV.json')
    for row in dev:
        a,b=(runner.raw_case(row,k) for k in ('prefix','gold'))
        x,y,_=runner.boundary(enc,a,b)
        assert len(x)+len(y)<=257,(row['id'],len(x)+len(y))
    for pair in common.read(common.BASE/'prose-context-fit/CROSSED.json'):
        for left in ('left','right'):
            for right in ('left','right'):
                x,y,_=runner.boundary(enc,pair[left]['x'].encode(),pair[right]['y'].encode())
                assert len(x)+len(y)<=257
    common.save('DEV.json',dev)
    assert (ROOT/'DEV.json').read_bytes()==(PARENT/'DEV.json').read_bytes()
    common.save('SCHEDULE.json.gz',old)
    budget=common.read(PARENT/'BUDGET.json')
    budget['B_teachers']=sum(counts.values())
    budget['tokenizers'][1]=digest
    common.save('BUDGET.json',budget)
    common.save('VOCAB_AUDIT.json',dict(documents=len(index),bytes=sum(x['bytes'] for x in index),
        counts=counts,overflow=overflow,vocabulary=3997,specials=6,byte_fallback=256))
    inputs=['study.py','TOKENIZER-C.json','DEV.json','SCHEDULE.json.gz','BUDGET.json','VOCAB_AUDIT.json',
            '../prose-tokenizer/PLAN.json','../prose-tokenizer/VOCAB_INDEX.json','../prose-tokenizer/run.py',
            '../prose-tokenizer/common.py','../prose-tokenizer/SCHEDULE.json.gz','../prose-tokenizer/TRAIN.json.gz',
            '../data/tokenizer.json','../prose-depth/train.py','../../model.py','../../../dialogue/tokenizer.py',
            '../../round10/word_bpe.py','../prose-context-fit/CROSSED.json']
    common.save('PLAN.json',dict(sha256={p:common.sha((ROOT/p).read_bytes()) for p in inputs},
         condition='C, conventional raw-byte frequency BPE, same frozen vocabulary material as B',
         internal_slot='B', budget=budget, config=runner.CONFIG, seed=runner.SEED, dropout=runner.DROPOUT_SEED))
    print('Matched budget',budget,counts,flush=True)

def main():
    command=sys.argv[1]
    if command=='prepare':
        prepare()
    elif command=='train':
        runner.train('B')
    elif command=='witness':
        runner.witness('B')
    elif command=='terminal':
        budget,_=runner.inputs()
        step=budget['updates']
        model,_=runner.restore('B',runner.git_state('B',step))
        runner.evaluate(model,'B',step,independent=True)
    else:
        raise ValueError(command)

if __name__=='__main__':
    main()
