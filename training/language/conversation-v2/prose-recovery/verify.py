"""Check loss alignment independently by constructing an explicit token/label mapping."""
from run import *

def audit():
    _,sched=read_inputs()
    docs=load(ROOT/'SOURCES.json.gz')
    old=load(BASE/'prose-ratio/SCHEDULE.json.gz')
    pool={(key,off):seq for item in old for (key,off),seq in zip(item['ids'],item['rows'],strict=True)}
    candidates={s['key']:s for s in load(ROOT/'CANDIDATES.json.gz')}
    seen=set()
    counts=collections.Counter()
    affected=collections.Counter()
    family=set()
    for item in sched:
        a,ay=batch(item['rows'],'A')
        b,by=batch(item['rows'],'B')
        for j,r in enumerate(item['rows']):
            ids=r['tokens']
            targets=ids[1:r['take']+1]
            assert ids==pool[r['key'],r['off']]
            assert ay[j][ay[j]!=-100].tolist()==by[j][by[j]!=-100].tolist()==targets
            assert not any(t==0 for t in targets)
            for i in range(r['off']+1,r['off']+1+r['take']):
                assert (r['key'],i) not in seen
                seen.add((r['key'],i))
            counts['short' if r['src']=='stair' else 'prose']+=len(targets)
            if edit:=r.get('insert'):
                k,extra=edit
                doc=docs[r['key']]
                assert r['src']!='stair' and r['off']==0 and len(extra)<=8
                assert doc['family'] not in family
                family.add(doc['family'])
                raw=b''.join(PIECES[i] for i in ids)
                cut=b''.join(PIECES[i] for i in ids[:k])
                assert doc['text'].encode().startswith(raw)
                assert cut.decode().endswith('。') and '。' in raw[len(cut):].decode()
                assert b[j,:len(ids)+len(extra)-1].tolist()==(ids[:k]+extra+ids[k:])[:-1]
                assert by[j,k-1:k+len(extra)-1].tolist()==[-100]*len(extra)
                assert by[j,k+len(extra)-1]==ids[k]
                assert all(t in SPACE for t in extra)
                if r['origin']=='greedy':
                    s=candidates[r['key']]
                    assert extra==s['accepted']==s['trajectory']['generated'][:len(extra)]
                    assert k==s['boundary']
                affected[r['origin']]+=r['take']-k+1
        assert item['targets']==int(ay.ne(-100).sum())==int(by.ne(-100).sum())
    assert counts=={'prose':200000,'short':200000}
    assert sum(affected.values())==load(ROOT/'AUDIT.json')['affected']
    print(dict(affected=affected,family=len(family),teachers=counts))

def check_results():
    plan,sched=read_inputs()
    for arm in ('A','B'):
        records=[json.loads(line) for line in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        assert len(records)==len(sched)
        for i,(r,item) in enumerate(zip(records,sched,strict=True),START+1):
            assert r['step']==i and r['targets']==item['targets']
        for step in plan['evaluation_steps'][2:]:
            p=ROOT/'artifacts'/f'{arm}-{step}'
            state=ratio['git_checkpoint'](p)
            assert state['cursor']==state['optimizer_step']==step
            assert state['ledger']==records[:step-START]
    for name in ('start','A','B'):
        heldout=load(ROOT/f'HELDOUT-{name}.json.gz')['rows']
        assert {r['id'] for r in heldout}=={r['id'] for r in load(ROOT/'DEV.json')}
        for r in heldout+load(ROOT/f'FIXED-HELDOUT-{name}.json.gz'):
            assert len(r['generated'])==len(r['steps'])
            for t,step in zip(r['generated'],r['steps'],strict=True):
                assert t==step['top'][0][0]

if __name__=='__main__':
    audit()
    if '--results' in sys.argv:check_results()
