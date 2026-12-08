"""Unmodified causal generation and isolated span restoration diagnostics."""
import math
import runpy
import sys

from study import ROOT, BASE, PARENT, DEPTH, MASK, POINTS, T, build, common, inputs, load, runner

def case_inputs():
    probes=common.read(ROOT/'PROBES.json')
    out=[]
    for r in probes:
        other=min((p for p in probes if p['id']!=r['id']),
                  key=lambda p:(abs(len(p['lead'])-len(r['lead'])),p['id']))
        stem=r['local']
        out.append(dict(**r,other_id=other['id'],inputs=dict(
            correct=[1]+r['before']+[MASK]+r['right']+[MASK],
            other=[1]+other['lead']+stem+[MASK]+r['right']+[MASK],
            short=[1]+stem+[MASK]+r['right']+[MASK],
            left=[1]+r['before']+[MASK,MASK],
            right=[1,MASK]+r['right']+[MASK])))
    return out

@T.inference_mode()
def restoration(arm,k,model):
    model.eval()
    _,pieces,_=runner.tokenizer('A')
    out=[]
    for r in case_inputs():
        y=r['target']
        x=r['inputs']['correct']
        pred=[]
        stop='known_length'
        for _ in y:
            tok=int(model(T.tensor([x+pred]))[0,-1].argmax())
            pred.append(tok)
            if tok==2:
                stop='EOS'
                break
        scores={m:runner.score(model,p,y) for m,p in r['inputs'].items() if len(p)+len(y)<=257}
        raw=b''.join(pieces[i] for i in y)
        out.append(dict(id=r['id'],band=r['band'],kind=r['kind'],inputs=r['inputs'],other_id=r['other_id'],
                        target=y,target_bytes=raw.hex(),scores=scores,pred=pred,
                        exact=y==pred,stop=stop,**runner.byte_payload(pred,pieces)))
    common.save(f'RESTORE-{arm}-{k}.json.gz',out)

def regression(k,model,dirpath,tag):
    read,save=runner.read,runner.save
    def redirect_read(path):
        return read(dirpath/'DEV.json' if path==ROOT/'DEV.json' else path)
    def redirect_save(name,value):
        assert name==f'EVAL-B-{k}-independent.json.gz'
        save(f'EVAL-B-{k}-regression-{tag}.json.gz',value)
    try:
        runner.read,runner.save=redirect_read,redirect_save
        runner.evaluate(model,'B',k,independent=True)
    finally:
        runner.read,runner.save=read,save

def gradient(model,k):
    _,schedule,selected=inputs()
    n=next(i for i,s in enumerate(selected) if s and len(s)>=2)
    a,b,c,d=build(schedule[n],selected[n])
    model.eval()
    rng=T.get_rng_state().clone()
    params=list(model.named_parameters())
    sha=lambda:common.sha(b''.join(p.detach().numpy().tobytes() for _,p in params))
    weight=sha()
    def probe(x,y):
        loss=T.nn.functional.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='sum')
        return T.autograd.grad(loss/(b.ne(-100).sum()+d.ne(-100).sum()),[p for _,p in params])
    first,second=probe(a,b),probe(c,d)
    def stats(v,w):
        dot=sum(float((a*b).sum()) for a,b in zip(v,w,strict=True))
        gn=lambda seq:math.sqrt(sum(float(a.square().sum()) for a in seq))
        x,y=gn(v),gn(w)
        combined=gn([a+b for a,b in zip(v,w,strict=True)])
        return dict(normal=x,restoration=y,combined=combined,dot=dot,cosine=dot/(x*y) if x*y else None)
    combined=stats(first,second)
    result=dict(step=k,train_batch=n+1,global_gradient=combined,after_clip=min(combined['combined'],1),groups={})
    for group in ('token','position',*(f'blocks.{i}' for i in range(8)),'norm'):
        ix=[j for j,(name,_) in enumerate(params) if name.startswith(group+'.')]
        result['groups'][group]=stats([first[j] for j in ix],[second[j] for j in ix])
    assert T.equal(T.get_rng_state(),rng) and sha()==weight
    result.update(rng_unchanged=True,weights_unchanged=True,optimizer_calls=0)
    common.save(f'GRAD-B-{k}.json',result)

def context(arm,k,model):
    parent=runpy.run_path(str(DEPTH/'diagnostics.py'))
    common.save(f'CONTEXT-{arm}-{k}.json.gz',parent['score_all'](model,parent['context_cases']()))

def cross_history(ka,kb):
    prior=runpy.run_path(str(DEPTH/'diagnostics.py'))
    rows,excluded=prior['histories'](ka,kb)
    common.save(f'HISTORY-{ka}-{kb}.json.gz',dict(excluded=excluded,
        scores={a:prior['score_all'](load(a,k),rows) for a,k in [('A',ka),('B',kb)]}))

def evaluate(arm,k):
    model=load(arm,k)
    if not (ROOT/f'EVAL-{arm}-{k}-independent.json.gz').exists():
        runner.evaluate(model,arm,k,independent=True)
    if not (ROOT/f'RESTORE-{arm}-{k}.json.gz').exists():
        restoration(arm,k,model)
    if not (ROOT/f'CONTEXT-{arm}-{k}.json.gz').exists():
        context(arm,k,model)
    if arm=='B':
        if not (ROOT/f'EVAL-B-{k}.json.gz').exists():
            runner.evaluate(model,arm,k)
        if k in POINTS:
            for directory,tag in ((PARENT,'144'),(DEPTH,'145')):
                if not (ROOT/f'EVAL-B-{k}-regression-{tag}.json.gz').exists():
                    regression(k,model,directory,tag)
        if k in (0,1818,5476):
            gradient(model,k)

if __name__=='__main__':
    if sys.argv[1]=='history':
        cross_history(*map(int,sys.argv[2:]))
    elif sys.argv[1]=='legacy':
        k=int(sys.argv[2])
        runner.evaluate(load('B',k),'B',k)
    else:
        evaluate(sys.argv[1],int(sys.argv[2]))
