"""Matched causal pretraining with selected targets relocated to suffix infilling."""
import math
import re
import resource
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PARENT=BASE/'prose-long-budget'
DEPTH=BASE/'prose-depth-6m'
sys.path.insert(0,str(BASE/'prose-tokenizer'))
import common
import run as runner

common.ROOT=runner.ROOT=ROOT
runner.SEED,runner.DROPOUT_SEED=140801,140802
T=runner.torch
MASK=5  # reserved_turn, absent from PR144; used twice, as input only
POINTS=(0,454,909,1818,3634,5476)

def inputs(locked=True):
    if locked:
        for name,sha in common.read(ROOT/'PLAN.json')['sha256'].items():
            assert common.sha((ROOT/name).read_bytes())==sha,name
    return common.read(PARENT/'BUDGET.json'),common.read(PARENT/'SCHEDULE.json.gz'),common.read(ROOT/'SPANS.json.gz')

def spans(tokens,pieces,lo=4,hi=16,fragment_start=False):
    body=tokens[1:len(tokens)-(tokens[-1]==2)]
    raw=b''.join(pieces[t] for t in body)
    text=raw.decode()
    byte=[0]
    for c in text:
        byte.append(byte[-1]+len(c.encode()))
    pos={0:1}
    at=0
    for j,t in enumerate(body,2):
        at+=len(pieces[t])
        pos[at]=j
    sentences=list(re.finditer(r'[^。！？\r\n]+[。！？]',text))
    for left,right in zip(sentences,sentences[1:]):
        if fragment_start and left is sentences[0] and not text[:left.start()].strip():
            continue
        if text[left.end():right.start()].strip():
            continue
        start=pos.get(byte[left.start()])
        end=pos.get(byte[right.end()])
        if start is None or end is None:
            continue
        # Script runs provide conservative substring boundaries, with particles only
        # in the immediately following visible context, never as stand-alone labels.
        runs=list(re.finditer(r'[一-龯々〆ヵヶ]{2,}|[ァ-ヺー]{3,}|[A-Za-z]{4,}',right.group()))
        for a,r in enumerate(runs):
            for s in runs[a:a+3]:
                if not re.match(r'(?:から|など|として|[のはをにへともがで、，。！？」）])',right.group()[s.end():]):
                    continue
                i=pos.get(byte[right.start()+r.start()])
                j=pos.get(byte[right.start()+s.end()])
                if i is None or j is None or not lo<=j-i<=hi or end-j<3 or end-start+3>257:
                    continue
                phrase=raw[byte[right.start()+r.start()]:byte[right.start()+s.end()]].decode()
                if re.search(r'[、，。！？「」（）()▲△■□\s]',phrase) or len(phrase)>24 or len(phrase.encode())<8:
                    continue
                # Reject exact copied answers even if the competing context tokenizes differently.
                prompt=b''.join(pieces[t] for t in tokens[start:i]+tokens[j:end])
                if phrase.encode() in prompt:
                    continue
                yield [i,j,start,end],phrase

def freeze():
    budget,schedule=common.read(PARENT/'BUDGET.json'),common.read(PARENT/'SCHEDULE.json.gz')
    _,pieces,_=runner.tokenizer('A')
    audit=defaultdict(Counter)
    selected=[]
    sample=defaultdict(list)
    for k,item in enumerate(schedule):
        window=[]
        for r,row in enumerate(item['rows']):
            doc,byte_start,_,tokens,*_=row
            source=item['source']
            if source=='stair':
                continue
            assert MASK not in tokens
            options=list(spans(tokens,pieces,fragment_start=byte_start!=0))
            summary=audit[f'{k//454}:{source}']
            summary.update(rows=1,teacher=len(tokens)-1,candidates=len(options))
            used=set()
            # Keep labels unique; closest deterministic approximation to ten percent per window.
            cap=round((len(tokens)-1)*.106)
            for (i,j,l,h),text in sorted(options,key=lambda s:(abs(s[0][1]-s[0][0]-9),s[0])):
                if used.intersection(range(i,j)) or len(used)+j-i>cap+3:
                    continue
                window.append([r,i,j,l,h])
                used.update(range(i,j))
                examples=sample[source]
                if len(examples)<8:
                    examples.append(dict(document=doc,byte_start=byte_start,update=k+1,
                        text=b''.join(pieces[t] for t in tokens[l:h]).decode(),target=text))
                if len(used)>=cap:
                    break
            summary.update(selected=len(used),no_selection=int(not used))
        selected.append(window)
    common.save('SPANS.json.gz',selected)
    common.save('SPAN_AUDIT.json',dict(by_interval_source=audit,samples=sample,
            targets=sum(j-i for batch in selected for _,i,j,_,_ in batch)))
    print('restoration targets',sum(j-i for batch in selected for _,i,j,_,_ in batch),flush=True)

def build(item,selected):
    rows=[r[3] for r in item['rows']]
    x,y=runner.helpers['make_batch'](rows)
    restore=[]
    for r,i,j,l,h in selected:
        # The first target is predicted after the second reserved delimiter.
        original=rows[r]
        assert y[r,i-1:j-1].tolist()==original[i:j] and all(t>=6 for t in original[i:j])
        y[r,i-1:j-1]=-100
        restore.append(([1]+original[l:i]+[MASK]+original[j:h]+[MASK],original[i:j]))
    if not restore:
        return x,y,None,None
    width=max(len(p)+len(g)-1 for p,g in restore)
    assert width<=256
    xr=T.zeros((len(restore),width),dtype=T.long)
    yr=T.full_like(xr,-100)
    for r,(prefix,gold) in enumerate(restore):
        inp=prefix+gold[:-1]
        xr[r,:len(inp)]=T.tensor(inp)
        yr[r,len(prefix)-1:len(inp)]=T.tensor(gold)
    return x,y,xr,yr

def update(model,opt,item,selected,k):
    wall,cpu=time.monotonic(),time.process_time()
    x,y,xr,yr=build(item,selected)
    normal=int(y.ne(-100).sum())
    restored=int(yr.ne(-100).sum()) if yr is not None else 0
    n=normal+restored
    assert n==sum(len(row[3])-1 for row in item['rows'])
    model.train()
    opt.param_groups[0]['lr']=item['lr']
    opt.zero_grad(set_to_none=True)
    ce=lambda a,b:T.nn.functional.cross_entropy(model(a).flatten(0,1),b.flatten(),
                                                ignore_index=-100,reduction='sum')
    plain=ce(x,y)
    (plain/n).backward()
    extra=0.
    if restored:
        infill=ce(xr,yr)
        (infill/n).backward()
        extra=float(infill.detach())
    norm=float(T.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in model.parameters()]
    opt.step()
    delta=math.sqrt(sum(float((p.detach()-q).square().sum()) for p,q in zip(model.parameters(),before)))
    nonpad=int(x.ne(0).sum())+(int(xr.ne(0).sum()) if restored else 0)
    raw=x.numel()+(xr.numel() if restored else 0)
    attention=x.shape[0]*x.shape[1]**2+(xr.shape[0]*xr.shape[1]**2 if restored else 0)
    return dict(step=k,targets=n,normal=normal,restored=restored,normal_ce=float(plain.detach())/normal,
                restored_ce=extra/restored if restored else None,loss=float((plain.detach()+extra)/n),
                norm=norm,clip=norm>1,delta=delta,lr=item['lr'],byte_count=item['bytes'],
                cumulative=item['cumulative'],cumulative_targets=item['cumulative_targets'],source=item['source'],
                seconds=time.monotonic()-wall,cpu=time.process_time()-cpu,
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                nonpad=nonpad,unscored=nonpad-n,raw_positions=raw,attention_proxy=attention,
                forward=1+int(bool(restored)),backward=1+int(bool(restored)))

def benchmark():
    budget,schedule,selected=inputs(False)
    model,opt=runner.setup()
    digest=runner.helpers['digest'](model,opt)
    original=common.read(DEPTH/'INIT-A.json')
    assert all(common.sha(p.detach().numpy().tobytes())==original['tensors'][key]['sha'] for key,p in model.named_parameters())
    plain=runner.step('A',model,opt,schedule[0],1)
    d=runner.helpers['digest'](model,opt)
    model,opt=runner.setup()
    same=update(model,opt,schedule[0],[],1)
    assert same['loss']==plain['loss'] and runner.helpers['digest'](model,opt)==d
    a=[__import__('json').loads(line) for line in (PARENT/'A-LEDGER.jsonl').read_text().splitlines()]
    assert len(a)==len(schedule)
    # Distributed samples preserve both caption and prose proportions.
    indices=[len(a)*j//64 for j in range(64)]
    rows=[update(model,opt,schedule[i],selected[i],i+1) for i in indices]
    base=sum(r['cpu'] for r in a)
    ratios={}
    for prose in (False,True):
        jj=[(i,r) for i,r in zip(indices,rows) if (r['source']!='stair')==prose]
        ratios[prose]=sum(r['cpu'] for i,r in jj)/sum(a[i]['cpu'] for i,r in jj)
    cost=0.
    choices=[]
    for k,(aa,s) in enumerate(zip(a,schedule),1):
        cost+=aa['cpu']*ratios[s['source']!='stair']
        choices.append((abs(cost-base),k,cost))
    _,k,cost=min(choices)
    common.save('BENCHMARK.json',dict(rows=rows,discarded=66,init_digest=digest,
        versus_unmodified_step_digest=d,cpu_ratios={str(k):v for k,v in ratios.items()},
        matched_step=k,predicted_cpu=cost,A_cpu=base))
    print('matched',k,'expected combined CPU seconds',cost,flush=True)

def points():
    return sorted({*POINTS[1:],common.read(ROOT/'BENCHMARK.json')['matched_step']})

def train():
    import json
    budget,schedule,selected=inputs()
    model,opt=runner.setup()
    rolling=common.output('rolling/B.pt')
    log=[]
    if rolling.exists():
        state=T.load(rolling,map_location='cpu',weights_only=True)
        model,opt=runner.restore('B',state)
        log=state['ledger']
        del state
    elif saved:=[k for k in points() if (ROOT/f'artifacts/B-{k}/checkpoint.json').is_file()]:
        state=runner.git_state('B',max(saved))
        model,opt=runner.restore('B',state)
        log=state['ledger']
        del state
    ledger=common.output('B-LEDGER.jsonl')
    if ledger.exists():
        stale=ledger.read_text().splitlines()[len(log):]
        if stale:
            common.save(f'DISCARDED-{time.time_ns()}.json',[json.loads(x) for x in stale])
    with ledger.open('w') as f:
        for row in log:
            f.write(json.dumps(row)+'\n')
        keep=set(points())
        for k in range(len(log)+1,len(schedule)+1):
            row=update(model,opt,schedule[k-1],selected[k-1],k)
            if k==1819:
                row['digest']=runner.helpers['digest'](model,opt)
            log.append(row)
            f.write(json.dumps(row)+'\n')
            f.flush()
            if k%80==0 or k in keep:
                state=runner.state('B',model,opt,k,log,budget)
                runner.write_pt('rolling/B.pt',state)
                if k in keep:
                    runner.archive('B',k,state)
                del state
                print(k,row['cumulative_targets'],row['loss'],flush=True)

def load(arm,k):
    if k==0:
        model,_=runner.setup()
        return model
    directory=PARENT if arm=='A' else ROOT
    try:
        runner.ROOT=directory
        state=runner.git_state(arm,k)
        model,_=runner.restore(arm,state)
        return model
    finally:
        runner.ROOT=ROOT

def witness():
    import json
    _,schedule,selected=inputs()
    model,opt=runner.restore('B',runner.git_state('B',1818))
    actual=update(model,opt,schedule[1818],selected[1818],1819)
    prior=json.loads((ROOT/'B-LEDGER.jsonl').read_text().splitlines()[1818])
    digest=runner.helpers['digest'](model,opt)
    assert digest==prior['digest']
    assert all(actual[k]==prior[k] for k in ('loss','delta','norm','targets','restored','lr'))
    common.save('RESUME.json',dict(step=1819,digest=digest,discarded=1))

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='points':
        print(*points(),sep='\n')
    elif cmd=='score':
        arm,k=sys.argv[2],int(sys.argv[3])
        runner.evaluate(load(arm,k),arm,k,independent='independent' in sys.argv[4:])
    else:
        globals()[cmd]()
