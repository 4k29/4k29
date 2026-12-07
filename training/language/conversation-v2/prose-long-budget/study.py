"""Single one-pass fresh-initialization trajectory; use the inherited CPU kernels."""
import json
import os
import resource
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'prose-tokenizer'
sys.path.insert(0,str(OLD))
import common
import run as runner

common.ROOT=runner.ROOT=ROOT
runner.SEED,runner.DROPOUT_SEED=140801,140802
base_tokenizer=runner.tokenizer
runner.tokenizer=lambda arm:base_tokenizer('A')
arm='A'

def inputs(locked=True):
    if locked:
        for path,sha in common.read(ROOT/'PLAN.json')['sha256'].items():
            assert common.sha((ROOT/path).read_bytes())==sha,path
    budget=common.read(ROOT/'BUDGET.json')
    return budget,common.read(ROOT/'SCHEDULE.json.gz')

runner.inputs=inputs

def benchmark():
    budget,schedule=inputs(False)
    model,opt=runner.setup()
    indices=[(i+1)*len(schedule)//15 for i in range(14)]
    rows=[]
    for k,i in enumerate(indices,1):
        rows.append(runner.step(arm,model,opt,schedule[i],k))
    elapsed=sum(x['seconds'] for x in rows)
    metrics=dict(times=rows,calls=len(rows),seconds=elapsed,
        targets_per_second=sum(x['targets'] for x in rows)/elapsed,
        bytes_per_second=sum(x['byte_count'] for x in rows)/elapsed,
        peak_rss_kib=max(x['rss_kib'] for x in rows),
        checkpoint_bytes_estimate=135_200_000, threads=runner.torch.get_num_threads(),
        predicted_train_hours=budget['targets']/(sum(x['targets'] for x in rows)/elapsed)/3600)
    common.save('BENCHMARK.json',metrics)
    print({k:v for k,v in metrics.items() if k!='times'},flush=True)

def train():
    budget,schedule=inputs()
    points=budget['points']
    rolling='rolling/A.pt'
    path=common.output(rolling)
    if path.is_file():
        state=runner.torch.load(path,map_location='cpu',weights_only=True)
    else:
        archives=[k for k in points[1:] if common.output(f'artifacts/A-{k}/checkpoint.json').is_file()]
        state=runner.git_state(arm,max(archives)) if archives else None
    if state is None:
        model,opt=runner.setup()
        cursor,ledger=0,[]
    else:
        model,opt=runner.restore(arm,state)
        cursor,ledger=state['cursor'],state['ledger']
        del state
    log=common.output('A-LEDGER.jsonl')
    if log.exists():
        partial=log.read_text().splitlines()[cursor:]
        if partial:
            common.save(f'DISCARDED-{time.time_ns()}.json',[json.loads(x) for x in partial])
    log.write_text(''.join(json.dumps(r)+'\n' for r in ledger))
    next_witness={k+1 for k in points[1:-1]}
    print('resume',cursor,'of',len(schedule),flush=True)
    for k in range(cursor+1,len(schedule)+1):
        item=schedule[k-1]
        row=runner.step(arm,model,opt,item,k)
        row.update(source=item['source'],cumulative_targets=item['cumulative_targets'])
        if k in next_witness:
            row['digest']=runner.helpers['digest'](model,opt)
        ledger.append(row)
        with log.open('a') as f:
            f.write(json.dumps(row)+'\n')
        if k%80==0 or k in points:
            state=runner.state(arm,model,opt,k,ledger,budget)
            runner.write_pt(rolling,state)
            if k in points:
                runner.archive(arm,k,state)
            del state
            print(k,row['cumulative_targets'],row['loss'],flush=True)

def score(k,independent):
    if k:
        state=runner.git_state(arm,k)
        model,_=runner.restore(arm,state)
        del state
    else:
        model,_=runner.setup()
    runner.evaluate(model,arm,k,independent=independent)

def witness():
    budget,schedule=inputs()
    k=budget['points'][3]
    state=runner.git_state(arm,k)
    model,opt=runner.restore(arm,state)
    row=runner.step(arm,model,opt,schedule[k],k+1)
    ref=json.loads(common.output('A-LEDGER.jsonl').read_text().splitlines()[k])
    assert all(row[p]==ref[p] for p in ('step','targets','loss','norm','delta','lr','byte_count'))
    digest=runner.helpers['digest'](model,opt)
    assert digest==ref['digest']
    common.save('RESUME.json',dict(step=k+1,digest=digest,discarded=1))

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='benchmark':benchmark()
    elif cmd=='train':train()
    elif cmd=='witness':witness()
    elif cmd=='score':score(int(sys.argv[2]),'independent' in sys.argv[3:])
