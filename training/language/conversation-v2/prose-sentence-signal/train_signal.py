"""Train the frozen perturbations with exact shared-prefix execution."""
import collections
import gzip
import json
import math
import resource
import runpy
import sys
import time

from weights import ROOT, BASE, OLD, PARENT, DELTA, load, save, sha
ratio=runpy.run_path(str(OLD/'run.py'))
torch=ratio['torch']
F=torch.nn.functional
INITIAL=985
POINTS=(1471,1959,2935)
LR=3e-5
def evaluate(model,rows,label):
    destination=ROOT/label
    assert destination.parent==ROOT and not destination.is_symlink()
    parent_files=[OLD/f'{label}.json.gz',PARENT/f'{label}.json.gz']
    before=[sha(p) if p.exists() else None for p in parent_files]
    ratio['evaluate'](model,rows,str(destination))
    assert destination.with_suffix('.json.gz').exists()
    assert before==[sha(p) if p.exists() else None for p in parent_files]


def config():
    plan=load(ROOT/'PLAN.json')
    for f,want in plan['inputs'].items():assert sha(ROOT/f)==want,f
    return plan,load(OLD/'SCHEDULE.json.gz'),load(ROOT/'WEIGHTS.json.gz')

def weight(x,y,block,arm):
    w=y.ne(-100).to(dtype=torch.float32)
    if block:
        dst=block[arm]
        donors=block['donor']
        assert len(dst)==len(donors)>0
        d=tuple(list(v) for v in zip(*donors))
        r=tuple(list(v) for v in zip(*dst))
        assert int(y[d].min())>=6 and int(y[r].min())>=6
        w[d]=1-DELTA
        w[r]=1+DELTA
    assert float(w.double().sum())==int(y.ne(-100).sum())
    return w

def update(m,o,item,meta,block=None,arm='B'):
    if block is None:
        z=ratio['update'](m,o,item,meta)
        return dict(z,unweighted=z['loss'],moved=0.)
    x,y=ratio['make_batch'](item['rows'])
    w=weight(x,y,block,arm)
    start=time.monotonic()
    cpu=time.process_time()
    m.train()
    o.param_groups[0]['lr']=LR
    o.zero_grad(set_to_none=True)
    scores=F.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none')
    n=item['targets']
    loss=(scores*w.flatten()).sum()/n
    raw=float(scores.detach().sum()/n)
    loss.backward()
    norm=float(torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in m.parameters()]
    o.step()
    delta=math.sqrt(sum(float((p.detach()-q).square().sum()) for p,q in zip(m.parameters(),before)))
    assert all(map(math.isfinite,(raw,float(loss.detach()),norm,delta)))
    source=collections.defaultdict(lambda:[0,0.,0.])
    rs=scores.detach().reshape_as(y)
    for i,((doc,_),seq) in enumerate(zip(item['ids'],item['rows'],strict=True)):
        acc=source[meta[doc]['src']]
        acc[0]+=len(seq)-1
        acc[1]+=float(rs[i].sum())
        acc[2]+=float((rs[i]*w[i]).sum())
    return dict(loss=float(loss.detach()),unweighted=raw,norm=norm,delta=delta,clip=norm>1,lr=LR,
         targets=n,nonpad=int(x.ne(0).sum()),length=x.shape[1],raw_positions=x.numel(),
         cpu=time.process_time()-cpu,wall=time.monotonic()-start,
         rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,moved=DELTA*len(block['donor']),by_source=dict(source))

def state_file(folder,m,o,step,ledger,plan):
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/'rolling.pt'
    q=p.with_suffix('.tmp')
    torch.save(dict(config=m.config,model=m.state_dict(),optimizer=o.state_dict(),torch_rng=torch.get_rng_state(),
      cursor=step,optimizer_step=step,ledger=ledger,plan_sha=sha(ROOT/'PLAN.json'),schedule_sha=plan['inputs']['../prose-ratio/SCHEDULE.json.gz']),q)
    q.replace(p)
    return p

def load_state(folder,git_only=False):
    return ratio['git_checkpoint'](folder) if git_only else ratio['r'].load_checkpoint(folder)

def diagnostic(m,item,block):
    x,y=ratio['make_batch'](item['rows'])
    old_mode=m.training
    rng=torch.get_rng_state()
    m.eval()
    n=item['targets']
    terms=F.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none').reshape_as(y)
    ix=lambda vv:tuple(zip(*vv))
    objectives={'ordinary':terms.sum()/n,'donor':terms[ix(block['donor'])].mean()}
    for k in 'BC':
        objectives[f'receiver_{k}']=terms[ix(block[k])].mean()
        objectives['weighted_'+k]=(weight(x,y,block,k)*terms).sum()/n
    named=list(m.named_parameters())
    vectors={k:torch.autograd.grad(v,[p for _,p in named],retain_graph=i+1<len(objectives))
             for i,(k,v) in enumerate(objectives.items())}
    def layer(name):
        fields=name.split('.')
        return '.'.join(fields[:2]) if fields[0]=='blocks' else fields[0]
    def dot(a,b,group):
        return math.fsum(float((x*y).sum()) for (name,_),x,y in zip(named,vectors[a],vectors[b],strict=True)
                         if group=='all' or layer(name)==group)
    out={}
    for group in ['all',*sorted({layer(name) for name,_ in named})]:
        norms={k:math.sqrt(dot(k,k,group)) for k in vectors}
        pairs={}
        for a,b in [('ordinary','weighted_B'),('ordinary','weighted_C'),('donor','receiver_B'),('donor','receiver_C')]:
            prod=dot(a,b,group)
            pairs[a+':'+b]=dict(dot=prod,cosine=prod/(norms[a]*norms[b]) if norms[a]*norms[b] else None)
        out[group]=dict(norms=norms,pairs=pairs)
    m.train(old_mode)
    assert torch.equal(rng,torch.get_rng_state())
    return out

def preflight():
    plan,schedule,blocks=config()
    meta=load(BASE/'prose-development/TRAIN_INDEX.json')
    first=min(map(int,blocks))
    item=schedule[first-986]
    m,o,_=ratio['start']()
    z=ratio['update'](m,o,item,meta)
    one=ratio['digest'](m,o)
    m,o,_=ratio['start']()
    x,y=ratio['make_batch'](item['rows'])
    w=weight(x,y,None,'B')
    assert torch.equal(w,y.ne(-100).float())
    m.train()
    o.zero_grad(set_to_none=True)
    scores=F.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none')
    loss=(scores*w.flatten()).sum()/item['targets']
    loss.backward()
    norm=float(torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True))
    o.step()
    two=ratio['digest'](m,o)
    assert one==two and norm==z['norm'] and float(loss.detach())==z['loss']
    m,o,_=ratio['start']()
    grad=diagnostic(m,item,blocks[str(first)])
    evaluate(m,[dict(id='route-probe',panel='train',prefix=[1,200],gold=[201],budget=1)],'routing-probe')
    save(ROOT/'PREFLIGHT.json',dict(output_isolation=True,unit_weight_match=True,update_digest=one,diagnostic=grad,
        nontraining_updates=2,wall_sample=z['wall'],rss_KiB=z['rss_KiB']))
    return plan

def training(arm):
    plan,schedule,blocks=config()
    first=min(map(int,blocks))
    meta=load(BASE/'prose-development/TRAIN_INDEX.json')
    old_log=[json.loads(line) for line in (OLD/'LEDGER.jsonl').read_text().splitlines()]
    regular=load(OLD/'DEV.json')+load(PARENT/'DEV.json')+load(BASE/'prose-development/MONITOR.json')
    path=ROOT/f'{arm}-LEDGER.jsonl'
    stage=ROOT/'rolling'/arm
    if (stage/'rolling.pt').exists():
        s=load_state(stage)
        m,o=ratio['restore']('A',s)
        cursor,ledger=s['cursor'],s['ledger']
        assert s['plan_sha']==sha(ROOT/'PLAN.json')
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        assert rows[:len(ledger)]==ledger
        if len(rows)>len(ledger):
            extra=ROOT/f'discard-{arm}-{time.time_ns()}.jsonl'
            extra.write_text(''.join(json.dumps(x)+'\n' for x in rows[len(ledger):]))
            path.write_text(''.join(json.dumps(x)+'\n' for x in ledger))
    elif arm=='shared':
        m,o,_=ratio['start']()
        cursor=INITIAL
        ledger=[]
    elif first==986:
        m,o,_=ratio['start']()
        cursor,ledger=985,[]
    else:
        s=load_state(ROOT/'rolling'/'shared')
        assert s['cursor']==first-1
        m,o=ratio['restore']('A',s)
        cursor,ledger=s['cursor'],[]
    end=first-1 if arm=='shared' else POINTS[-1]
    for step in range(cursor+1,end+1):
        item=schedule[step-986]
        entry=update(m,o,item,meta,blocks.get(str(step)),arm)
        entry['step']=step
        assert entry['targets']==item['targets'] and entry['nonpad']==entry['targets']
        if arm=='shared':
            old=old_log[step-986]
            assert all(entry[k]==old[k] for k in ('loss','norm','delta','targets','raw_positions','lr')),step
        ledger.append(entry)
        with path.open('a') as out:out.write(json.dumps(entry)+'\n')
        if step%100==0 or step in POINTS or step==end:state_file(stage,m,o,step,ledger,plan)
        if arm=='shared' and step==end:
            save(ROOT/'SHARED.json',dict(step=step,digest=ratio['digest'](m,o),matched_A_updates=len(ledger)))
            ratio['r'].archive(state_file(ROOT/'artifacts'/f'shared-{step}',m,o,step,ledger,plan))
        if arm!='shared' and step in POINTS:
            folder=ROOT/'artifacts'/f'{arm}-{step}'
            if step>=1959:ratio['r'].archive(state_file(folder,m,o,step,ledger,plan))
            key=str(first)
            save(ROOT/f'GRAD-{arm}-{step}.json',diagnostic(m,schedule[first-986],blocks[key]))
            evaluate(m,regular,f'{arm}-{step}')
        if step%100==0 or step==end or step in POINTS:
            print(arm,step,entry['loss'],flush=True)

if __name__=='__main__':
    arm=sys.argv[1]
    if arm=='preflight':preflight()
    else:training(arm)
