import sys,torch,time,resource,math,hashlib,json,random,re,subprocess
from pathlib import Path
from torch.nn import functional as F
root=Path(__file__).resolve().parent
base=root.parent
parent=base/'prose-long-budget'
mtp=base/'prose-mtp'
sys.path.insert(0,str(base/'prose-tokenizer'))
import run as r,common
common.ROOT=r.ROOT=root
save,read=common.save,common.read
enc,pieces,sha=r.tokenizer('A')
def raw(t):return b''.join(pieces[i] for i in t)
def restore(arm='A',k=0):
    r.ROOT=root if k else parent
    s=r.git_state(arm if k else 'A',k or 5476)
    r.ROOT=root
    m,o=r.setup()
    assert s['config']==m.config and s['tokenizer_sha']==sha
    m.load_state_dict(s['model'])
    o.load_state_dict(s['optimizer'])
    assert all(int(v['step'])==5476+k for v in o.state.values())
    torch.set_rng_state(s['rng'])
    return m,o
@torch.no_grad()
def gen(m,x,limit=216,rng=None,n=160):
    ts=[];p=[];stop='tokens'
    for i in range(n):
        if len(x)+i>=256:stop='context';break
        prob=m(torch.tensor([x+ts]))[0,-1].softmax(0)
        t=int(prob.argmax() if rng is None else torch.multinomial(prob,1,generator=rng))
        ts.append(t);p.append(float(prob[t]))
        if t==2:stop='EOS';break
        if len(raw(ts))>=limit:stop='bytes';break
    return dict(tokens=ts,p=p,hex=raw(ts).hex(),text=raw(ts).decode(errors='replace'),stop=stop)
def timed():
    return [time.process_time(),time.monotonic(),resource.getrusage(resource.RUSAGE_SELF).ru_maxrss]
def ul(z,t):
    a=z.gather(1,t[:,None]).flatten()
    b=z.scatter(1,t[:,None],-torch.inf).logsumexp(1)
    return F.softplus(a-b).mean()
def ce(m,item):
    x,y=r.batch('A',item)
    return F.cross_entropy(m(x).flatten(0,1),y.flatten(),reduction='sum')/y.ne(-100).sum()
def negative(m,rows):
    batch=[v['x']+v['out']['tokens'][:max(v['idx'])+1] for v in rows]
    x,y=r.helpers['make_batch'](batch)
    mask=torch.zeros_like(y,dtype=torch.bool)
    for i,v in enumerate(rows):
        for j in v['idx']:
            col=len(v['x'])-1+j
            assert y[i,col]==v['out']['tokens'][j]>=6
            mask[i,col]=True
    m.eval()
    z=m(x)[mask]
    return z,y[mask],int(x.ne(0).sum()),x.numel()
def step(m,o,item,rows):
    t=timed()
    o.zero_grad(set_to_none=True)
    o.param_groups[0]['lr']=3e-5
    m.train()
    c=ce(m,item)
    c.backward()
    u=0.;n=q=b=0
    if rows:
        rng=torch.get_rng_state()
        z,y,q,b=negative(m,rows)
        v=ul(z,y)
        (.1*v).backward()
        u=float(v.detach());n=len(y)
        assert torch.equal(rng,torch.get_rng_state())
    norm=float(torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in m.parameters()]
    o.step()
    delta=math.sqrt(sum(float((p.detach()-a).square().sum()) for p,a in zip(m.parameters(),before)))
    end=timed()
    x,y=r.batch('A',item)
    return dict(ce=float(c.detach()),ul=u,n=n,targets=int(y.ne(-100).sum()),inputs=q+int(x.ne(0).sum()),padded=b+x.numel(),passes=1+bool(n),norm=norm,clip=norm>1,delta=delta,cpu=end[0]-t[0],wall=end[1]-t[1],rss=end[2])
def grad(m,item,v):
    rng=torch.get_rng_state()
    m.eval()
    a=ce(m,item)
    z,y,*_=negative(m,[v])
    b=ul(z,y)
    def vec(loss):return torch.cat([p.flatten() for p in torch.autograd.grad(loss,m.parameters())])
    x,w=vec(a),vec(b)
    assert torch.equal(rng,torch.get_rng_state()) and w[:3997*320].norm()>0 and w[-100000:].norm()>0
    return dict(ce=float(a.detach()),ul=float(b.detach()),cos=float(F.cosine_similarity(x,w,0)),main=float(x.norm()),negative=float(w.norm()),weighted=float(w.norm())*.1,total=float((x+.1*w).norm()))
