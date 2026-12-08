"""Train fourteen layers with the exact PR144 teacher batches and LR."""
import json
import math
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PARENT=BASE/'prose-long-budget'
OLD=BASE/'prose-tokenizer'
sys.path.insert(0,str(OLD))
import common
import run as runner

common.ROOT=runner.ROOT=ROOT
runner.SEED,runner.DROPOUT_SEED=140801,140802
config_a=runner.CONFIG.copy()
runner.CONFIG={**config_a,'layers':14}
legacy_tokenizer=runner.tokenizer
legacy_batch=runner.batch
runner.tokenizer=lambda arm:legacy_tokenizer('A')
runner.batch=lambda arm,item:legacy_batch('A',item)

def records(path):
    return [json.loads(row) for row in path.read_text().splitlines()]

def inputs(locked=True):
    if locked:
        for name,digest in common.read(ROOT/'PLAN.json')['sha256'].items():
            assert common.sha((ROOT/name).read_bytes())==digest,name
    return common.read(PARENT/'BUDGET.json'),common.read(PARENT/'SCHEDULE.json.gz')

runner.inputs=inputs

def saves():
    budget,_=inputs()
    return sorted({*budget['points'][1:],common.read(ROOT/'COMPUTE.json')['point']})

def initialization():
    for name,config in [('A',config_a),('B',runner.CONFIG)]:
        runner.torch.manual_seed(runner.SEED)
        model=runner.Decoder(config.copy())
        params={}
        for key,t in model.named_parameters():
            t=t.detach()
            params[key]=dict(n=t.numel(),mean=float(t.mean()),std=float(t.std(unbiased=False)),sha=common.sha(t.numpy().tobytes()))
        total=sum(row['n'] for row in params.values())
        assert total==({'A':11225280,'B':18623040}[name])
        common.save('INIT-'+name+'.json',dict(config=config,parameters=total,tensors=params,init_seed=runner.SEED,
                                               dropout_seed=runner.DROPOUT_SEED))

def preflight():
    initialization()
    budget,schedule=inputs(False)
    a=records(PARENT/'A-LEDGER.jsonl')
    assert len(a)==len(schedule)==5476
    for j,(row,item) in enumerate(zip(a,schedule,strict=True),1):
        assert (row['step'],row['targets'],row['byte_count'],row['lr'])==(
            j,sum(len(x[3])-1 for x in item['rows']),item['bytes'],item['lr'])
    model,opt=runner.setup()
    ix=[(j+1)*len(a)//25 for j in range(24)]
    measured=[runner.step('B',model,opt,schedule[j],i) for i,j in enumerate(ix,1)]
    ratio=sum(r['cpu'] for r in measured)/sum(a[j]['cpu'] for j in ix)
    cpu=sum(x['cpu'] for x in a)
    cost=0
    options=[]
    for k,r in enumerate(a,1):
        cost+=r['cpu']*ratio
        options.append((abs(cost-cpu),k,cost))
    _,point,estimate=min(options)
    wall=sum(r['seconds'] for r in measured)
    common.save('BENCHMARK.json',dict(samples=measured,prior_indices=ix,discarded=len(measured),
        teachers_per_second=sum(r['targets'] for r in measured)/wall,peak_rss_kib=max(r['rss_kib'] for r in measured),
        wall_seconds=wall,threads=runner.torch.get_num_threads()))
    common.save('COMPUTE.json',dict(point=point,ratio=ratio,reference_cpu=cpu,predicted_cpu=estimate,
        criterion='Closest cumulative PR144 CPU scaled by preregistered 24-paired-batch CPU ratio to PR144 terminal CPU. FLOPs proxy 6 × parameters × nonPAD tokens, Attention length effects omitted.'))
    print(point,ratio,sum(r['targets'] for r in measured)/wall,flush=True)

def load(arm,k):
    if not k:
        runner.torch.manual_seed(runner.SEED)
        return runner.Decoder((config_a if arm=='A' else runner.CONFIG).copy())
    if arm=='B':
        model,_=runner.restore('B',runner.git_state('B',k))
        return model
    original=runner.ROOT
    runner.ROOT=PARENT
    try:
        state=runner.git_state('A',k)
    finally:
        runner.ROOT=original
    assert state['config']==config_a and state['cursor']==state['optimizer_step']==k
    assert state['tokenizer_sha']==runner.tokenizer('A')[2]
    assert state['plan_sha']==common.sha((PARENT/'PLAN.json').read_bytes())
    model=runner.Decoder(config_a.copy())
    model.load_state_dict(state['model'])
    return model

def train():
    budget,schedule=inputs()
    points=saves()
    path=common.output('rolling/B.pt')
    if path.is_file():
        state=runner.torch.load(path,map_location='cpu',weights_only=True)
    else:
        saved=[k for k in points if (ROOT/f'artifacts/B-{k}/checkpoint.json').is_file()]
        state=runner.git_state('B',max(saved)) if saved else None
    if state is None:
        model,opt=runner.setup()
        k,log=0,[]
    else:
        model,opt=runner.restore('B',state)
        k,log=state['cursor'],state['ledger']
        del state
    file=common.output('B-LEDGER.jsonl')
    if file.is_file():
        replay=file.read_text().splitlines()[k:]
        if replay:
            common.save(f'DISCARDED-{time.time_ns()}.json',[json.loads(r) for r in replay])
    file.write_text(''.join(json.dumps(x)+'\n' for x in log))
    print('resume',k,'of',len(schedule),flush=True)
    witness=budget['points'][3]+1
    for cursor in range(k+1,len(schedule)+1):
        item=schedule[cursor-1]
        row=runner.step('B',model,opt,item,cursor)
        row.update(cumulative_targets=item['cumulative_targets'],source=item['source'])
        if cursor==witness:
            row['digest']=runner.helpers['digest'](model,opt)
        log.append(row)
        with file.open('a') as out:
            out.write(json.dumps(row)+'\n')
        if cursor%80==0 or cursor in points:
            s=runner.state('B',model,opt,cursor,log,budget)
            runner.write_pt('rolling/B.pt',s)
            if cursor in points:
                runner.archive('B',cursor,s)
            del s
            print(cursor,row['cumulative_targets'],row['loss'],flush=True)

def witness():
    budget,schedule=inputs()
    k=budget['points'][3]
    model,opt=runner.restore('B',runner.git_state('B',k))
    row=runner.step('B',model,opt,schedule[k],k+1)
    ref=records(ROOT/'B-LEDGER.jsonl')[k]
    assert all(row[p]==ref[p] for p in ('step','loss','norm','delta','targets','lr'))
    digest=runner.helpers['digest'](model,opt)
    assert digest==ref['digest']
    common.save('RESUME.json',dict(step=k+1,digest=digest,discarded=1))

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='preflight':preflight()
    elif cmd=='train':train()
    elif cmd=='score':
        arm,k=sys.argv[2],int(sys.argv[3])
        runner.evaluate(load(arm,k),arm,k,independent='independent' in sys.argv[4:])
    elif cmd=='witness':witness()
    elif cmd=='points':print(*saves(),sep='\n')
