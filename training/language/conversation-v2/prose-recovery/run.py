"""Execute the precommitted A/B study and recover each finite AdamW update."""
import math
import resource
import time

from recovery import *

REGULAR=[BASE/'prose-ratio/DEV.json',BASE/'prose-boundary-weights/DEV.json',
         BASE/'prose-sentence-signal/DEV.json',BASE/'prose-development/MONITOR.json']
PERTURB={'clean':[], 'LF1':[16], 'LF2':[16]*2, 'LF4':[16]*4,
         'LF8':[16]*8, 'LF16':[16]*16, 'space8':[38]*8, 'mixed8':[16,38]*4}

def read_inputs():
    plan=load(ROOT/'PLAN.json')
    for name,digest in plan['inputs'].items():
        assert sha(ROOT/name)==digest,name
    return plan,load(ROOT/'SCHEDULE.json.gz')

def regular():
    rows={}
    for p in REGULAR:
        for r in load(p):
            rows[r['id']]=r
    return list(rows.values())

def update(m,o,item,arm):
    x,y=batch(item['rows'],arm)
    n=item['targets']
    assert int(y.ne(-100).sum())==n
    t,cpu=time.monotonic(),time.process_time()
    m.train()
    o.zero_grad(set_to_none=True)
    o.param_groups[0]['lr']=3e-5
    scores=torch.nn.functional.cross_entropy(m(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none')
    loss=scores.sum()/n
    loss.backward()
    norm=float(torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in m.parameters()]
    o.step()
    delta=math.sqrt(sum(float((p.detach()-q).square().sum()) for p,q in zip(m.parameters(),before)))
    value=float(loss.detach())
    assert math.isfinite(value) and math.isfinite(delta)
    splits=collections.defaultdict(lambda:[0,0.])
    for r,ce in zip(item['rows'],scores.detach().reshape_as(y).sum(1).tolist(),strict=True):
        group=splits['short' if r['src']=='stair' else 'prose']
        group[0]+=r['take']
        group[1]+=ce
    return dict(targets=n,loss=value,norm=norm,clip=norm>1,delta=delta,lr=3e-5,
        nonpad=int(x.ne(0).sum()),shape=list(x.shape),padding=int(x.eq(0).sum()),by_group=dict(splits),
        step=int(next(iter(o.state.values()))['step']),seconds=time.monotonic()-t,cpu=time.process_time()-cpu,
        rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def save_state(folder,m,o,step,ledger):
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'rolling.pt'
    tmp=path.with_suffix('.tmp')
    torch.save(dict(config=m.config,model=m.state_dict(),optimizer=o.state_dict(),
        torch_rng=torch.get_rng_state(),cursor=step,optimizer_step=step,ledger=ledger,
        plan_sha=sha(ROOT/'PLAN.json'),schedule_sha=sha(ROOT/'SCHEDULE.json.gz')),tmp)
    tmp.replace(path)
    return path

@torch.inference_mode()
def validate(m,cases):
    m.eval()
    for r in cases:
        assert r['prefix'] and len(r['prefix'])+len(r['gold'])<=257
        assert r['gold'] or r['panel']=='caption'
        ratio['old']['gold_scores'](m,r['prefix'],r['gold'])

@torch.inference_mode()
def fixed(m,cases,name):
    result=[]
    for r in cases:
        for label,extra in PERTURB.items():
            prefix=r['prefix']+extra
            gold=r['gold'][:min(32,257-len(r['prefix'])-16)]
            ref=ratio['old']['gold_scores'](m,prefix,gold)
            row=probes(m,prefix,gold,min(48,256-len(r['prefix'])-16))
            first=next((i for i,t in enumerate(row['generated']) if t not in SPACE and t!=2),None)
            collapsed=None
            if extra:
                # Keep canonical positions of the reference suffix. Inserted
                # formatting tokens share the position of the joining boundary.
                def collapse(_, args):
                    idx=args[0].clone()
                    k=len(r['prefix'])
                    idx[k:k+len(extra)]=k
                    idx[k+len(extra):]-=len(extra)
                    return (idx,)
                hook=m.position.register_forward_pre_hook(collapse)
                try:collapsed=ratio['old']['gold_scores'](m,prefix,gold)
                finally:hook.remove()
            result.append(dict(id=r['id'],condition=label,added=extra,prefix=prefix,gold=gold,
                    collapsed_logp=collapsed,
                    logp=ref,first_nonformat=first,**row))
    save(ROOT/f'FIXED-{name}.json.gz',result)

def preflight():
    _,sched=read_inputs()
    site=next(item for item in sched if any(r.get('insert') for r in item['rows']))
    mx,my=batch(site['rows'],'A')
    prev_x,prev_y=ratio['make_batch']([r['tokens'] for r in site['rows']])
    assert torch.equal(mx,prev_x) and torch.equal(my,prev_y)
    m,o=start()
    initial=ratio['digest'](m,o)
    observed=ratio['update'](m,o,dict(rows=[r['tokens'] for r in site['rows']],ids=[(r['key'],r['off']) for r in site['rows']],targets=site['targets']),
         {r['key']:{'src':r['src']} for r in site['rows']})
    expected=ratio['digest'](m,o)
    m,o=start()
    again=update(m,o,site,'A')
    assert all(observed[k]==again[k] for k in ('targets','nonpad','loss','norm','delta','lr'))
    assert ratio['digest'](m,o)==expected
    validate(m,regular())
    save(ROOT/'PREFLIGHT.json',dict(initial=initial,unit_update_match=expected,discarded_optimizer_calls=2,
        stage_disk_bytes=__import__('shutil').disk_usage(ROOT).free,sample=again,torch=str(torch.__version__)))

def train(arm):
    plan,sched=read_inputs()
    milestones=plan['evaluation_steps']
    rolling=ROOT/'rolling'/arm
    disk=rolling/'rolling.pt'
    ledger_path=ROOT/f'{arm}-LEDGER.jsonl'
    if disk.exists():
        state=ratio['r'].load_checkpoint(rolling)
        assert state['plan_sha']==sha(ROOT/'PLAN.json')
        m,o=ratio['restore']('A',state)
        cursor,ledger=state['cursor'],state['ledger']
        if ledger_path.exists():
            recorded=[json.loads(line) for line in ledger_path.read_text().splitlines()]
            assert recorded[:len(ledger)]==ledger
            if recorded[len(ledger):]:
                save(ROOT/f'DISCARDED-{arm}-{time.time_ns()}.json',recorded[len(ledger):])
                ledger_path.write_text(''.join(json.dumps(r)+'\n' for r in ledger))
        del state
    else:
        m,o=start()
        cursor,ledger=START,[]
    for i in range(cursor-START,len(sched)):
        rec=update(m,o,sched[i],arm)
        step=i+START+1
        assert rec['step']==step
        if step==milestones[2]+1:
            rec['resume_digest']=ratio['digest'](m,o)
        ledger.append(rec)
        with ledger_path.open('a') as f:f.write(json.dumps(rec)+'\n')
        if step%40==0 or step in milestones:save_state(rolling,m,o,step,ledger)
        if step in milestones:
            name=f'{arm}-{step}'
            if step in milestones[2:]:
                ratio['r'].archive(save_state(ROOT/'artifacts'/name,m,o,step,ledger))
            snapshot(m,name)
        if step%40==0 or step in milestones:print(arm,step,rec['loss'],flush=True)

def snapshot(m,name):
    rows=regular()
    ratio['evaluate'](m,rows,str(ROOT/name))
    fixed(m,[r for r in rows if r['panel']=='signal-holdout'][:4],name)

def terminal():
    plan,_=read_inputs()
    cases=load(ROOT/'DEV.json')
    for arm in ('start','A','B'):
        if arm=='start':
            m,_=start()
        else:
            folder=ROOT/'artifacts'/f"{arm}-{plan['evaluation_steps'][-1]}"
            state=ratio['git_checkpoint'](folder)
            m,_=ratio['restore']('A',state)
        if not (ROOT/f'HELDOUT-{arm}.json.gz').exists():
            ratio['evaluate'](m,cases,str(ROOT/f'HELDOUT-{arm}'))
        if not (ROOT/f'FIXED-HELDOUT-{arm}.json.gz').exists():
            fixed(m,cases[:8],f'HELDOUT-{arm}')

def witness(arm):
    plan,sched=read_inputs()
    step=plan['evaluation_steps'][2]
    state=ratio['git_checkpoint'](ROOT/'artifacts'/f'{arm}-{step}')
    m,o=ratio['restore']('A',state)
    fresh=update(m,o,sched[step-START],arm)
    actual=json.loads((ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()[step-START])
    digest=ratio['digest'](m,o)
    assert actual['resume_digest']==digest
    for k in ('step','loss','norm','delta','targets','nonpad','shape','by_group'):
        assert fresh[k]==actual[k],k
    save(ROOT/f'RESUME-{arm}.json',dict(git_only=True,step=step+1,digest=digest,discarded_calls=1))

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='train':train(sys.argv[2])
    elif mode=='preflight':preflight()
    elif mode=='initial':snapshot(start()[0],f'start-{START}')
    elif mode=='terminal':terminal()
    elif mode=='witness':witness(sys.argv[2])
    else:raise ValueError(mode)
