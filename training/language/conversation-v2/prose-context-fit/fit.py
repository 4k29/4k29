"""Ordinary CE plus matched positive CE and optional crossed-context ranking."""
from pathlib import Path
import hashlib
import io
import inspect
import subprocess
import json
import math
import resource
import runpy
import sys
import time

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PARENT=BASE/'prose-recovery'
sys.path.insert(0,str(PARENT))
import run as previous
from recovery import START,ratio,torch,batch,load,save,sha,start
F=torch.nn.functional
LAMBDA_POS=.1
LAMBDA_RANK=.1
STAGES=(2935,3031,3127,3320)

def inputs():
    plan=load(ROOT/'PLAN.json')
    for path,digest in plan['files'].items():
        if path=='fit.py':
            repo=ROOT.parents[3]
            original=subprocess.check_output(['git','show','2e56f0e:'+str((ROOT/path).relative_to(repo))],cwd=repo)
            assert hashlib.sha256(original).hexdigest()==digest,path
        else:assert sha(ROOT/path)==digest,path
    return load(PARENT/'SCHEDULE.json.gz'),load(ROOT/'AUX.json')

def cross_batch(pair,unconditional=False):
    a,b=pair['left'],pair['right']
    prefixes=[a['prefix'],a['prefix'],b['prefix'],b['prefix']]
    targets=[a['gold'],b['gold'],a['gold'],b['gold']]
    if unconditional:prefixes=[[1]]*4
    sequences=[p+y for p,y in zip(prefixes,targets,strict=True)]
    width=max(len(s)-1 for s in sequences)
    assert width<=256
    x=torch.zeros((4,width),dtype=torch.long)
    y=torch.full_like(x,-100)
    for i,(p,t,s) in enumerate(zip(prefixes,targets,sequences,strict=True)):
        x[i,:len(s)-1]=torch.tensor(s[:-1])
        y[i,len(p)-1:len(s)-1]=torch.tensor(t)
    return x,y

def cross(model,pair,unconditional=False):
    x,y=cross_batch(pair,unconditional)
    scores=-F.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none').reshape_as(y)
    return [s[m!=-100] for s,m in zip(scores,y,strict=True)]

def terms(logp):
    s11,s12,s21,s22=(r.mean() for r in logp)
    pos=-(s11+s22)/2
    rank=(F.softplus(s12-s11)+F.softplus(s21-s22))/2
    return pos,rank,(s11,s12,s21,s22)

def update(model,optimizer,item,pair,arm):
    x,y=batch(item['rows'],'A')
    n=item['targets']
    assert int(y.ne(-100).sum())==n
    t,cpu=time.monotonic(),time.process_time()
    model.train()
    optimizer.zero_grad(set_to_none=True)
    optimizer.param_groups[0]['lr']=3e-5
    main=F.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none').sum()/n
    loss=main
    auxiliary=None
    if pair:
        rng=torch.get_rng_state()
        model.eval()
        try:logp=cross(model,pair)
        finally:model.train()
        assert torch.equal(rng,torch.get_rng_state())
        pos,rank,scores=terms(logp)
        loss=main+LAMBDA_POS*pos
        if arm=='C':loss=loss+LAMBDA_RANK*rank
        auxiliary=dict(id=pair['id'],positive_tokens=logp[0].numel()+logp[3].numel(),
                        negative_scored_tokens=logp[1].numel()+logp[2].numel(),
                        scores=[float(s.detach()) for s in scores],pos=float(pos.detach()),rank=float(rank.detach()),
                        negative_gradient=arm=='C',additional_forwards=1)
    loss.backward()
    norm=float(torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in model.parameters()]
    optimizer.step()
    delta=math.sqrt(sum(float((p.detach()-q).square().sum()) for p,q in zip(model.parameters(),before,strict=True)))
    after=int(next(iter(optimizer.state.values()))['step'])
    raw=float(loss.detach())
    assert math.isfinite(raw) and math.isfinite(delta)
    return dict(step=after,targets=n,main=float(main.detach()),aux=auxiliary,loss=raw,norm=norm,
        clip=norm>1.,clip_post=min(norm,1.),delta=delta,lr=3e-5,forwards=1+int(pair is not None),
        shape=list(x.shape),nonpad=int(x.ne(0).sum()),
        seconds=time.monotonic()-t,cpu=time.process_time()-cpu,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def diagnostic(model,item,pair):
    """Read gradients in eval mode without writing buffers or consuming training RNG."""
    was_training=model.training
    state=torch.get_rng_state()
    model.eval()
    params=list(model.named_parameters())
    x,y=batch(item['rows'],'A')
    normal=F.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none').sum()/item['targets']
    pos,rank,_=terms(cross(model,pair))
    objectives=dict(main=normal,pos=pos,rank=rank,combined_B=normal+LAMBDA_POS*pos,
                    combined_C=normal+LAMBDA_POS*pos+LAMBDA_RANK*rank)
    try:
        grads={name:torch.autograd.grad(loss,[p for _,p in params],retain_graph=True)
               for name,loss in objectives.items()}
        norms={}
        for name,grad in grads.items():
            parts={key:float(g.norm()) for (key,_),g in zip(params,grad,strict=True)}
            norm=math.sqrt(sum(v*v for v in parts.values()))
            norms[name]=dict(loss=float(objectives[name].detach()),norm=norm,clip_post=min(norm,1.),
                             by_parameter=parts,shared_embedding=parts['token.weight'])
        cos={}
        for a,b in [('main','pos'),('main','rank'),('pos','rank'),('main','combined_C'),('combined_B','combined_C')]:
            dot=sum(float((p*q).sum()) for p,q in zip(grads[a],grads[b],strict=True))
            cos[f'{a}:{b}']=dot/(norms[a]['norm']*norms[b]['norm'])
        return dict(losses=norms,cosine=cos)
    finally:
        model.train(was_training)
        assert torch.equal(state,torch.get_rng_state())

def checkpoint(folder,m,o,step,ledger):
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/'rolling.pt'
    tmp=p.with_suffix('.tmp')
    torch.save(dict(config=m.config,model=m.state_dict(),optimizer=o.state_dict(),
        torch_rng=torch.get_rng_state(),cursor=step,optimizer_step=step,ledger=ledger,
        plan_sha=sha(ROOT/'PLAN.json'),schedule_sha=sha(PARENT/'SCHEDULE.json.gz'),aux_sha=sha(ROOT/'AUX.json')),tmp)
    tmp.replace(p)
    return p

def regular():
    rows=previous.regular()
    # The first three panels have a fixed legacy reference and captions.
    return [r for r in rows if r['panel'] in {'fixed','extra','caption','train'}]

@torch.inference_mode()
def matches(m,pairs,name):
    m.eval()
    rows=[]
    for pair in pairs:
        q=cross(m,pair)
        unconditional=cross(m,pair,True)
        rows.append(dict(id=pair['id'],logps=[r.tolist() for r in q],
                         unconditional=[r.tolist() for r in unconditional]))
    save(ROOT/f'FIT-{name}.json',rows)

def evaluate(m,name):
    ratio['evaluate'](m,regular(),str(ROOT/name))
    fixed_cases=[r for r in previous.regular() if r['panel']=='signal-holdout'][:4]
    # Inherited supplement writes to its own directory unless rebound.
    inherited=inspect.unwrap(previous.fixed).__globals__
    original_root=inherited['ROOT']
    inherited['ROOT']=ROOT
    try:previous.fixed(m,fixed_cases,name)
    finally:inherited['ROOT']=original_root
    assert (ROOT/f'FIXED-{name}.json.gz').is_file()
    matches(m,load(ROOT/'MONITOR.json'),name)

def preflight():
    sched,aux=inputs()
    m,o=start()
    initial=ratio['digest'](m,o)
    expected=previous.update(m,o,sched[0],'A')
    digest=ratio['digest'](m,o)
    m,o=start()
    observed=update(m,o,sched[0],None,'B')
    assert ratio['digest'](m,o)==digest
    assert all(expected[k]==observed[k] for k in ('norm','targets','loss','delta','step','lr'))
    m,o=start()
    key=next(iter(aux))
    g=diagnostic(m,sched[int(key)-START-1],aux[key])
    assert ratio['digest'](m,o)==initial
    assert all(.1*g['losses'][term]['norm']<g['losses']['main']['norm'] for term in ('pos','rank'))
    save(ROOT/'PREFLIGHT.json',dict(initial=initial,same_update_digest=digest,discarded_updates=2,diagnostic=g))

def train(arm):
    sched,aux=inputs()
    rolling=ROOT/'rolling'/arm
    ledger_path=ROOT/f'{arm}-LEDGER.jsonl'
    if (rolling/'rolling.pt').exists():
        state=ratio['r'].load_checkpoint(rolling)
        assert state['plan_sha']==sha(ROOT/'PLAN.json')
        m,o=ratio['restore']('A',state)
        ledger=state['ledger']
        cursor=state['cursor']
        del state
        if ledger_path.exists():
            prior=[json.loads(x) for x in ledger_path.read_text().splitlines()]
            assert prior[:len(ledger)]==ledger
            if len(prior)>len(ledger):
                save(ROOT/f'{arm}-DISCARDED-{time.time_ns()}.json',prior[len(ledger):])
                ledger_path.write_text(''.join(json.dumps(r)+'\n' for r in ledger))
    else:
        m,o=start()
        cursor,ledger=START,[]
    key=next(iter(aux))
    for step in range(cursor+1,STAGES[-1]+1):
        item=sched[step-START-1]
        rec=update(m,o,item,aux.get(str(step)),arm)
        assert rec['step']==step
        if step==3128:rec['resume_digest']=ratio['digest'](m,o)
        ledger.append(rec)
        with ledger_path.open('a') as f:f.write(json.dumps(rec)+'\n')
        if step%40==0 or step in STAGES:checkpoint(rolling,m,o,step,ledger)
        if step in STAGES:
            name=f'{arm}-{step}'
            if step>=3127:ratio['r'].archive(checkpoint(ROOT/'artifacts'/name,m,o,step,ledger))
            save(ROOT/f'GRAD-{name}.json',diagnostic(m,sched[int(key)-START-1],aux[key]))
            evaluate(m,name)
        if step%40==0 or step in STAGES:print(arm,step,rec['loss'],flush=True)

def load_point(arm,step):
    if arm=='start':return start()
    folder=(PARENT if arm=='A' else ROOT)/'artifacts'/f'{arm}-{step}'
    return ratio['restore']('A',ratio['git_checkpoint'](folder))

def witness(arm):
    sched,aux=inputs()
    m,o=load_point(arm,3127)
    r=update(m,o,sched[3127-START],aux.get('3128'),arm)
    match=json.loads((ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()[3127-START])
    digest=ratio['digest'](m,o)
    assert digest==match['resume_digest']
    assert all(r[k]==match[k] for k in ('step','targets','main','aux','loss','norm','delta','lr'))
    save(ROOT/f'RESUME-{arm}.json',dict(step=3128,digest=digest,discarded_updates=1))

def terminal():
    sched,aux=inputs()
    key=next(iter(aux))
    for arm in ('start','A','B','C'):
        model,_=load_point(arm,3320)
        if arm in {'start','A'}:
            save(ROOT/f'GRAD-{arm}-terminal.json',diagnostic(model,sched[int(key)-START-1],aux[key]))
        ratio['evaluate'](model,load(ROOT/'FREE.json'),str(ROOT/f'HELDOUT-{arm}'))
        matches(model,load(ROOT/'CROSSED.json'),f'HELDOUT-{arm}')
    for arm,step in [('start',2935),('A',3127),('A',3320)]:
        m,_=load_point(arm,step)
        matches(m,load(ROOT/'MONITOR.json'),f'{arm}-{step}')

if __name__=='__main__':
    job=sys.argv[1]
    if job=='preflight':preflight()
    elif job=='train':train(sys.argv[2])
    elif job=='witness':witness(sys.argv[2])
    elif job=='terminal':terminal()
    else:raise ValueError(job)
