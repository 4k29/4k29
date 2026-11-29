"""Verify frozen weights, input identity, ledgers, Git archives and greedy traces."""
import json
import math
import subprocess
import sys
from fractions import Fraction
from train_weights import ROOT,BASE,OLD,config,load_state,ratio,torch,weight,update
from weights import PIECES,WS,compute,load,save,sha

def log(path):
    return [json.loads(x) for x in path.read_text().splitlines()]

def archived(folder,step):
    s=load_state(folder,git_only=True)
    assert s['cursor']==s['optimizer_step']==step
    model,optimizer=ratio['restore']('A',s)
    assert {int(v['step']) for v in optimizer.state.values()}=={step}
    assert sum(p.numel() for p in model.parameters())==11_225_280
    return s,ratio['digest'](model,optimizer)

def witness(arm):
    _,schedule,blocks=config()
    mid=1959
    s=load_state(ROOT/'artifacts'/f'{arm}-{mid}',git_only=True)
    m,o=ratio['restore']('A',s)
    step=mid+1
    entry=update(m,o,schedule[step-986],load(BASE/'prose-development/TRAIN_INDEX.json'),blocks.get(str(step)),arm)
    selected={k:entry[k] for k in ('loss','unweighted','norm','delta','targets')}
    actual=next(x for x in log(ROOT/f'{arm}-LEDGER.jsonl') if x['step']==step)
    assert all(actual[k]==v for k,v in selected.items())
    print(json.dumps(dict(step=step,metrics=selected,digest=ratio['digest'](m,o))))

def verify(collect_witness=False):
    plan,schedule,blocks=config()
    assert sha(ROOT/'PLAN.json')==(ROOT/'PLAN.sha256').read_text().split()[0]
    check,audit=compute()
    assert check==blocks and json.loads(json.dumps(audit))==load(ROOT/'AUDIT.json')
    assert len(schedule)==1950 and sum(x['targets'] for x in schedule)==plan['targets']
    total=Fraction(0)
    worst=0.
    jsource=load(BASE/'prose-development/TRAIN_INDEX.json')
    for key,b in blocks.items():
        item=schedule[int(key)-986]
        x,y=ratio['make_batch'](item['rows'])
        assert int(y.ne(-100).sum())==item['targets']
        for k in ('donor','B','C'):
            assert len({tuple(z) for z in b[k]})==len(b[k])
            for row,col in b[k]:
                doc,_=item['ids'][row]
                assert jsource[doc]['src']!='stair'
                assert int(y[row,col]) not in (0,1,2,3,4,5)
                if k=='donor':assert x[row,col-1]==x[row,col]==y[row,col]==16
                else:assert int(y[row,col]) not in WS
        for arm in 'BC':
            assert {tuple(z) for z in b['donor']}.isdisjoint(map(tuple,b[arm]))
            tensor=weight(x,y,b,arm)
            worst=max(worst,abs(float(tensor.double().sum())-item['targets']))
            assert torch.equal(tensor>0,y.ne(-100))
        total+=Fraction(3*len(b['donor']),4)
    assert total==Fraction(21,4)
    a=log(OLD/'LEDGER.jsonl')
    assert len(a)==len(schedule)
    a_state,a_digest=archived(OLD/'artifacts/B-2935',2935)
    assert a_state['ledger']==a
    assert a_state['schedule_sha']==plan['inputs']['../prose-ratio/SCHEDULE.json.gz']
    m,o,initial=ratio['start']()
    assert initial['optimizer_step']==985
    assert ratio['digest'](m,o)==load(OLD/'BENCHMARK.json')['start_digest']
    del m,o,initial

    shared=log(ROOT/'shared-LEDGER.jsonl')
    first=min(map(int,blocks))
    assert len(shared)==first-986
    for i,entry in enumerate(shared):
        assert entry['step']==i+986 and entry['moved']==0
        assert all(entry[k]==a[i][k] for k in ('loss','norm','delta','targets','nonpad','raw_positions','lr'))
    fork,h=archived(ROOT/'artifacts'/f'shared-{first-1}',first-1)
    assert fork['ledger']==shared and h==load(ROOT/'SHARED.json')['digest']
    assert fork['plan_sha']==sha(ROOT/'PLAN.json')
    digests={'A':a_digest,'fork':h}
    for arm in 'BC':
        entries=log(ROOT/f'{arm}-LEDGER.jsonl')
        assert len(entries)+len(shared)==len(schedule)
        for step,entry in enumerate(entries,first):
            item=schedule[step-986]
            assert entry['step']==step and entry['targets']==item['targets']==entry['nonpad']
            assert entry['lr']==item['lr']==3e-5 and entry['length']==a[step-986]['length']
            assert entry['raw_positions']==a[step-986]['raw_positions']
            assert entry['moved']==.75*len(blocks.get(str(step),{}).get('donor',[]))
            assert all(math.isfinite(entry[k]) for k in ('loss','unweighted','norm','delta','cpu','wall'))
        for point in (1959,2935):
            s,digests[f'{arm}-{point}']=archived(ROOT/'artifacts'/f'{arm}-{point}',point)
            assert s['ledger']==entries[:point-first+1] and s['plan_sha']==sha(ROOT/'PLAN.json')
            if point==2935:
                assert s['config']==a_state['config']
                assert s['optimizer']['param_groups']==a_state['optimizer']['param_groups']
                assert torch.equal(s['torch_rng'],a_state['torch_rng'])

    assert load(ROOT/'PREFLIGHT.json')['unit_weight_match']
    assert load(ROOT/'PROVENANCE.json')['windows_verified']==sum(len(x['rows']) for x in schedule)
    dev={r['id']:r for r in load(ROOT/'DEV.json')}
    reg={r['id']:r for r in load(OLD/'DEV.json')+load(BASE/'prose-development/MONITOR.json')}
    evaluations={**{f'heldout-{n}':dev for n in ('start','A','B','C')},
                 **{f'{n}-{p}':reg for n in 'BC' for p in (1959,2935)}}
    for step in (1471,1959):
        label=f'A-{step}-extra'
        if (ROOT/f'{label}.json.gz').exists():evaluations[label]={k:r for k,r in reg.items() if r['panel']=='ratio-heldout'}

    for name,expected in evaluations.items():
        rows=load(ROOT/f'{name}.json.gz')['rows']
        assert {r['id'] for r in rows}==expected.keys() and len(rows)==len(expected)
        for r in rows:
            e=expected[r['id']]
            assert r['gold']==e['gold'] and len(r['ref'])==len(r['gold'])
            assert r['generated']==[step['top'][0][0] for step in r['steps']]
            assert len(r['generated'])<=min(e['budget'],256-len(e['prefix']))
            assert b''.join(PIECES[x] for x in r['generated']).hex()==r['rawBytesHex']
            assert (r['generated'][-1]==2)==(r['stop']=='EOS')
    if collect_witness:
        pairs={}
        for arm in 'BC':
            a,b=[json.loads(subprocess.check_output([sys.executable,__file__,'witness',arm])) for _ in range(2)]
            assert a==b
            pairs[arm]=a
        save(ROOT/'COLD_RESUME.json',dict(digests=digests,witness=pairs,fp32_batch_max_abs_delta=worst,discarded_calls=4))
    else:
        cold=load(ROOT/'COLD_RESUME.json')
        assert cold['digests']==digests and cold['discarded_calls']==4
        assert cold['fp32_batch_max_abs_delta']==worst
    print('PASS: identical input/label/mask schedule, conserved weights, actual ledgers, Git-only states and raw greedy outputs')

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='witness':witness(sys.argv[2])
    else:verify('--witness' in sys.argv)
