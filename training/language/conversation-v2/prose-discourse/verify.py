"""Validate raw coverage, exact short-text matching, schedules and cold restore."""
from collections import Counter, defaultdict
import json

from setup_study import ROOT, OLD, common, runner, inputs

def read_ledger(arm):
    return [json.loads(line) for line in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]

def verify_data():
    base=common.read(OLD/'TRAIN.json.gz')
    replacements=common.read(ROOT/'REPLACEMENTS.json.gz')
    import unicodedata
    def norm(raw):
        return ''.join(unicodedata.normalize('NFKC',raw).casefold().split())
    def grams(raw):
        return (raw[i:i+20] for i in range(len(raw)-19))
    held=[r for r in common.read(ROOT/'DEV.json') if r['panel']=='independent']
    protected={g for r in held for g in grams(norm(r['prefix']+r['gold']))}
    families={norm(r['title']) for r in held}
    assert len(held)==len(families)==38
    source={}
    wanted={r['id'] for r in replacements.values()}
    for row in common.source():
        if row['id'] in wanted:
            source[row['id']]=row
        if row['source']!='stair':
            assert protected.isdisjoint(grams(norm(row['text'])))
            assert norm(row['family'].split('|')[-1]) not in families
    for key,r in replacements.items():
        original=base[key]
        licensed=source[r['id']]
        assert licensed['text']==r['text'] and licensed['family']==r['family']
        assert licensed['source']==r['source']==original['source']
        assert common.sha(r['text'].encode())==r['sha']
        assert r['eos']==(licensed['tokens'][-1]==2)
        base[r['id']]=r
    _,pieces,digest=runner.tokenizer('A')
    receipts={}
    for arm in 'AB':
        budget,sched=inputs(arm)
        assert budget['tokenizers'][0]==budget['tokenizers'][1]==digest
        coverage=defaultdict(list)
        records=set()
        stats=Counter()
        caption_batches=[]
        for row in sched:
            captions=[]
            for ident,o,n,t,_ in row['rows']:
                doc=base[ident]
                raw=doc['text'].encode()
                assert raw[o:o+n]==b''.join(pieces[i] for i in t)
                coverage[ident].append((o,o+n))
                assert t[0]==1 and 2 not in t[:-1]
                if t[-1]==2:
                    assert o+n==len(raw)
                records.add(ident)
                stats.update(bytes=n, targets=len(t)-1,eos=t[-1]==2)
                if doc['source']=='stair':
                    captions.append((ident,o,n,t))
            caption_batches.append(captions)
            assert stats['bytes']==row['cumulative']
        for ident,spans in coverage.items():
            end=0
            for begin,next_end in sorted(spans):
                assert begin==end
                end=next_end
            assert end==len(base[ident]['text'].encode())
        assert len({base[k]['sha'] for k in records})==len(records)
        receipts[arm]=(stats,caption_batches)
    assert receipts['A'][1]==receipts['B'][1]
    assert receipts['A'][0]['eos']==receipts['B'][0]['eos']
    return {k:v[0] for k,v in receipts.items()}

def main():
    print('Raw byte and schedule audit',verify_data(),flush=True)
    a,b=(common.read(ROOT/f'EVAL-{arm}-0.json.gz') for arm in 'AB')
    assert len(a)==len(b)==73
    for left,right in zip(a,b,strict=True):
        assert {k:v for k,v in left.items() if k!='seconds'}=={k:v for k,v in right.items() if k!='seconds'}
    a,b=(common.read(ROOT/f'CROSS-{arm}-0.json.gz') for arm in 'AB')
    assert a==b
    _,pieces,_=runner.tokenizer('A')
    k=common.read(ROOT/'BUDGET.json')['updates']
    a,b=(common.read(ROOT/f'EVAL-{arm}-{k}-independent.json.gz') for arm in 'AB')
    assert len(a)==len(b)==38
    for left,right in zip(a,b,strict=True):
        assert all(left[k]==right[k] for k in ('id','prefix_bytes','gold_bytes','prefix','target'))
        for row in (left,right):
            assert b''.join(pieces[t] for t in row['tokens']).hex()==row['rawBytesHex']
    for arm in 'AB':
        budget,schedule=inputs(arm)
        log=read_ledger(arm)
        assert len(log)==len(schedule)
        for k,(item,r) in enumerate(zip(schedule,log,strict=True),1):
            assert (r['step'],r['targets'],r['byte_count'],r['cumulative'],r['lr'])==(
                k,sum(len(s[3])-1 for s in item['rows']),item['bytes'],item['cumulative'],item['lr'])
        for k in budget['points'][2:]:
            s=runner.git_state(arm,k)
            assert s['ledger']==log[:k] and s['cursor']==s['optimizer_step']==k
            assert {int(r['step']) for r in s['optimizer']['state'].values()}=={k}
            model,opt=runner.restore(arm,s)
            assert sum(p.numel() for p in model.parameters())==11225280
        n=budget['points'][2]
        witness=common.read(ROOT/f'RESUME-{arm}.json')
        assert witness['digest']==log[n]['digest'] and witness['step']==n+1
    print('Complete states and cross-process digests validated.')

if __name__=='__main__':
    main()
