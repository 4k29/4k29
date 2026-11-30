"""Check manuscript positions, conserved weighted batches, and cold restart evidence."""
import json
import math
import subprocess
import sys

from train_signal import ROOT,BASE,OLD,PARENT,config,load_state,ratio,torch,weight,update
from weights import PIECES,DELTA,load,save,sha,prepare

def ledger(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

def checkpoint(folder,step):
    state=load_state(folder,git_only=True)
    assert state['cursor']==state['optimizer_step']==step
    m,o=ratio['restore']('A',state)
    assert {int(q['step']) for q in o.state.values()}=={step}
    assert sum(p.numel() for p in m.parameters())==11225280
    return state,ratio['digest'](m,o)

def witness(arm):
    _,schedule,blocks=config()
    s=load_state(ROOT/'artifacts'/f'{arm}-1959',git_only=True)
    m,o=ratio['restore']('A',s)
    meta=load(BASE/'prose-development/TRAIN_INDEX.json')
    end=min(int(k) for k in blocks if int(k)>1959)
    log=ledger(ROOT/f'{arm}-LEDGER.jsonl')
    metrics=[]
    for k in range(1960,end+1):
        r=update(m,o,schedule[k-986],meta,blocks.get(str(k)),arm)
        selected={key:r[key] for key in ('loss','unweighted','norm','delta','targets','moved')}
        assert all(log[k-986][key]==v for key,v in selected.items())
        metrics.append(selected)
    print(json.dumps(dict(last_step=end,steps=end-1959,digest=ratio['digest'](m,o),metrics=metrics)))

def verify(prove=False):
    plan,schedule,blocks=config()
    assert sha(ROOT/'PLAN.json')==(ROOT/'PLAN.sha256').read_text().split()[0]
    assert sum(b['targets'] for b in schedule)==1999899 and len(schedule)==1950
    generated,audit=prepare(store=False)
    assert generated==blocks and json.loads(json.dumps(audit))==load(ROOT/'AUDIT.json')
    assert min(map(int,blocks))==986 and audit['moved']==5634.84375
    for step,block in blocks.items():
        batch=schedule[int(step)-986]
        x,y=ratio['make_batch'](batch['rows'])
        donors={tuple(i) for i in block['donor']}
        b,c=({tuple(i) for i in block[k]} for k in 'BC')
        assert len(donors)==len(b)==len(c)==len(block['donor'])
        assert not (b&c or b&donors or c&donors)
        for arm in 'BC':
            q=weight(x,y,block,arm)
            assert float(q.double().sum())==batch['targets']
            assert torch.equal(q>0,y.ne(-100))
        assert all(batch['ids'][row][0].split(':')[0]!='stair' for row,_ in donors|b|c)
    a,h=checkpoint(OLD/'artifacts/B-2935',2935)
    assert a['ledger']==ledger(OLD/'LEDGER.jsonl')
    assert a['schedule_sha']==plan['inputs']['../prose-ratio/SCHEDULE.json.gz']
    m,o,initial=ratio['start']()
    assert initial['optimizer_step']==985 and ratio['digest'](m,o)==load(OLD/'BENCHMARK.json')['start_digest']
    del m,o,initial
    hashes={'A':h}
    for arm in 'BC':
        log=ledger(ROOT/f'{arm}-LEDGER.jsonl')
        for k,(entry,batch,z) in enumerate(zip(log,schedule,a['ledger'],strict=True),986):
            assert entry['step']==k and entry['targets']==entry['nonpad']==batch['targets']
            assert entry['length']==z['length'] and entry['raw_positions']==z['raw_positions'] and entry['lr']==batch['lr']
            assert entry['moved']==DELTA*len(blocks.get(str(k),{}).get('donor',[]))
            assert all(math.isfinite(entry[j]) for j in ('loss','unweighted','delta','norm','wall','cpu'))
        for point in (1959,2935):
            key=f'{arm}-{point}'
            s,hashes[key]=checkpoint(ROOT/'artifacts'/key,point)
            assert s['ledger']==log[:point-985] and s['plan_sha']==sha(ROOT/'PLAN.json')
            if point==2935:
                assert s['config']==a['config'] and s['optimizer']['param_groups']==a['optimizer']['param_groups']
                assert torch.equal(a['torch_rng'],s['torch_rng'])
    preflight=load(ROOT/'PREFLIGHT.json')
    assert preflight['output_isolation'] and preflight['unit_weight_match']
    normal=load(OLD/'DEV.json')+load(PARENT/'DEV.json')+load(BASE/'prose-development/MONITOR.json')
    independent=load(ROOT/'DEV.json')
    expected={**{f'{n}-{step}':normal for n in 'BC' for step in (1471,1959,2935)},
              **{f'heldout-{n}':independent for n in ('start','A','B','C')},
              'A-1959-extra36':load(PARENT/'DEV.json')}
    for label,cases in expected.items():
        by_id={r['id']:r for r in cases}
        rows=load(ROOT/f'{label}.json.gz')['rows']
        assert len(rows)==len(cases) and {r['id'] for r in rows}==by_id.keys()
        for r in rows:
            e=by_id[r['id']]
            assert r['gold']==e['gold'] and len(r['ref'])==len(r['gold'])
            assert len(r['generated'])<=min(e['budget'],256-len(e['prefix']))
            assert r['generated']==[step['top'][0][0] for step in r['steps']]
            assert b''.join(PIECES[t] for t in r['generated']).hex()==r['rawBytesHex']
            assert (r['generated'][-1]==2)==(r['stop']=='EOS')
    if prove:
        evidence={}
        for arm in 'BC':
            x,y=[json.loads(subprocess.check_output([sys.executable,__file__,'witness',arm])) for _ in range(2)]
            assert x==y
            evidence[arm]=x
        save(ROOT/'COLD_RESUME.json',dict(digests=hashes,witnesses=evidence,
             nontraining_updates=2*sum(x['steps'] for x in evidence.values())))
    else:assert load(ROOT/'COLD_RESUME.json')['digests']==hashes
    print('PASS: matched provenance, exact weight budgets, ledgers, Git-only states and raw greedy outputs')

if __name__=='__main__':
    if sys.argv[1:2]==['witness']:witness(sys.argv[2])
    else:verify('--witness' in sys.argv)
