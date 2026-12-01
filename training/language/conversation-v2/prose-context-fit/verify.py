"""Verify frozen data, update evidence and exact Git checkpoint payloads."""
import ast
import collections
import gzip
import hashlib
from fit import *

def verify_data():
    sched,aux=inputs()
    repo=ROOT.parents[3]
    relative=(ROOT/'fit.py').relative_to(repo)
    frozen=subprocess.check_output(['git','show',f'2e56f0e:{relative}'],cwd=repo).decode()
    def computational_definitions(text):
        return {node.name:ast.dump(node) for node in ast.parse(text).body
                if isinstance(node,ast.FunctionDef) and node.name not in {'inputs','evaluate'}}
    assert computational_definitions(frozen)==computational_definitions((ROOT/'fit.py').read_text())
    parent_plan=load(PARENT/'PLAN.json')
    current=load(ROOT/'PLAN.json')
    start=ratio['git_checkpoint'](BASE/'prose-ratio/artifacts/B-2935')
    assert start['cursor']==start['optimizer_step']==2935
    assert {int(s['step']) for s in start['optimizer']['state'].values()}=={2935}
    assert sum(row['targets'] for row in start['ledger'])==1_999_899
    assert parent_plan['targets']==[200000,200000] and current['main_targets']==400000
    counts=collections.Counter()
    for item in sched:
        assert item['targets']==sum(r['take'] for r in item['rows'])
        for r in item['rows']:counts['short' if r['src']=='stair' else 'prose']+=r['take']
    assert counts=={'short':200000,'prose':200000}
    assert len(sched)==385 and 3128 in map(int,aux)
    assert set(collections.Counter(p['id'] for p in aux.values()).values())=={2}
    doses=collections.Counter(min((int(i)-2936)//96,3) for i in aux)
    assert max(doses.values())-min(doses.values())<=1
    train=load(ROOT/'TRAIN_PAIRS.json')
    tested=load(ROOT/'CROSSED.json')
    free=load(ROOT/'FREE.json')
    pieces=ratio['PIECES']
    all_families=[]
    for panel in (train,tested):
        for pair in panel:
            x,y=cross_batch(pair)
            for i,side in enumerate(('left','right')):
                r=pair[side]
                all_families.append(r['family'])
                assert r['provenance']['license'].startswith('CC BY-SA')
                for j in (i,i+2):assert y[j][y[j]!=-100].tolist()==r['gold']
                raw=b''.join(pieces[t] for t in r['prefix']+r['gold'])
                assert raw.decode()==r['x']+r['y'] and raw.hex()==r['raw_hex']
                assert hashlib.sha256(raw).hexdigest()==r['text_sha']
    all_families.extend(r['title'] for r in free)
    assert len(all_families)==len(set(all_families))
    found={}
    wanted={r[s]['key']:r[s] for r in train for s in ('left','right')}
    with gzip.open(BASE/'modern-corpus/next-foundation/corpus.jsonl.gz','rt') as f:
        for line in f:
            r=json.loads(line)
            if r['id'] not in wanted:continue
            pick=wanted[r['id']]
            assert r['split']=='train' and pick['x']+pick['y'] in r['text']
            assert r['provenance']==pick['provenance']['source']
            found[r['id']]=True
    assert set(found)==set(wanted)
    print(dict(doses=doses,normal_targets=counts,train=len(train),cross=len(tested),free=len(free)))

def verify_result():
    sched,aux=inputs()
    a=[json.loads(x) for x in (PARENT/'A-LEDGER.jsonl').read_text().splitlines()]
    assert [(r['step'],r['targets'],r['lr']) for r in a]==[(i,r['targets'],3e-5) for i,r in enumerate(sched,2936)]
    parent=ratio['git_checkpoint'](PARENT/'artifacts/A-3320')
    assert parent['cursor']==parent['optimizer_step']==3320 and parent['ledger']==a
    assert parent['schedule_sha']==sha(PARENT/'SCHEDULE.json.gz')
    replay=load(ROOT/'CONTROL-REPLAY.json')
    assert replay['step']==3031 and replay['discarded']==len(replay['updates'])==96
    for witness,retained in zip(replay['updates'],a[:96],strict=True):
        assert all(retained[k]==v for k,v in witness.items())
    assert {int(s['step']) for s in parent['optimizer']['state'].values()}=={3320}
    control=load(ROOT/'CONTROL_REFS.json')
    for arm in 'AB':
        manifest=load(PARENT/'artifacts'/f'{arm}-3320'/'checkpoint.json')
        assert control[arm]['checkpoint']==manifest['sha256']
    for arm in 'BC':
        ledger=[json.loads(x) for x in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        assert len(ledger)==385
        for prev,now in zip(a,ledger,strict=True):
            step=now['step']
            assert all(prev[k]==now[k] for k in ('step','targets','lr','shape','nonpad'))
            assert math.isfinite(now['loss'])
            if str(step) in aux:
                pair=aux[str(step)]
                targets=sum(len(pair[s]['gold']) for s in ('left','right'))
                log=now['aux']
                assert log['positive_tokens']==log['negative_scored_tokens']==targets
                assert log['id']==pair['id'] and log['negative_gradient']==(arm=='C')
                assert now['forwards']==2
                expected=now['main']+.1*log['pos']+(.1*log['rank'] if arm=='C' else 0.)
            else:
                assert now['aux'] is None and now['forwards']==1
                expected=now['main']
            assert abs(expected-now['loss'])<1e-6,(arm,step)
        for discarded in ROOT.glob(f'{arm}-DISCARDED-*.json'):
            for old in load(discarded):
                retained=ledger[old['step']-2936]
                volatile={'seconds','cpu','rss'}
                assert {k:v for k,v in retained.items() if k not in volatile}=={
                    k:v for k,v in old.items() if k not in volatile}
        for step in (3127,3320):
            state=ratio['git_checkpoint'](ROOT/'artifacts'/f'{arm}-{step}')
            assert state['cursor']==state['optimizer_step']==step
            assert state['ledger']==ledger[:step-2935]
            assert state['config']==parent['config']
            assert {int(s['step']) for s in state['optimizer']['state'].values()}=={step}
            assert state['plan_sha']==sha(ROOT/'PLAN.json')
            assert state['aux_sha']==sha(ROOT/'AUX.json')
            assert state['schedule_sha']==parent['schedule_sha']
        # No auxiliary RNG draws and unchanged ordinary shapes across the run.
        assert torch.equal(state['torch_rng'],parent['torch_rng'])
        assert load(ROOT/f'RESUME-{arm}.json')['digest']==ledger[3128-2936]['resume_digest']
    for arm in ('start','A','B','C'):
        cases=load(ROOT/'FREE.json')
        out=load(ROOT/f'HELDOUT-{arm}.json.gz')['rows']
        assert [r['id'] for r in out]==[r['id'] for r in cases]
        for r,c in zip(out,cases,strict=True):
            assert r['gold']==c['gold'] and len(r['ref'])==len(c['gold'])
            assert len(r['generated'])==len(r['steps'])
            assert [p['top'][0][0] for p in r['steps']]==r['generated']
            for k,v in ratio['old']['byte_payload'](r['generated'],ratio['PIECES']).items():assert r[k]==v
        for p,r in zip(load(ROOT/'CROSSED.json'),load(ROOT/f'FIT-HELDOUT-{arm}.json'),strict=True):
            assert p['id']==r['id']
            a,b=[len(p[s]['gold']) for s in ('left','right')]
            assert [len(x) for x in r['logps']]==[a,b,a,b]
            assert r['unconditional'][0]==r['unconditional'][2]
            assert r['unconditional'][1]==r['unconditional'][3]
    print('Matched optimizer ledgers, all Git states, replay digests, and raw greedy audited.')

if __name__=='__main__':
    verify_data()
    if '--results' in sys.argv:verify_result()
