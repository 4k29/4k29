import hashlib,json,sys,time,resource,math
from pathlib import Path
import torch
from torch.nn import functional as F
root=Path(__file__).resolve().parent
base=root.parent
parent=base/'prose-sequence-ul'
sys.path.insert(0,str(base/'prose-tokenizer'))
import run as r, common
common.ROOT=root
r.ROOT=parent
save,read=common.save,common.read
enc,parts,sha=r.tokenizer('A')
def raw(t):return b''.join(parts[i] for i in t)
def digest(m):
    return common.sha(b''.join(p.detach().numpy().tobytes() for p in m.parameters()))
def restore():
    s=r.git_state('A',364)
    m,o=r.setup()
    assert s['config']==m.config and s['tokenizer_sha']==sha and s['optimizer_step']==5840
    assert s['plan_sha']==common.sha((parent/'PLAN.json').read_bytes())
    m.load_state_dict(s['model'])
    o.load_state_dict(s['optimizer'])
    assert all(int(v['step'])==5840 for v in o.state.values())
    assert sum(p.numel() for p in m.parameters())==11225280
    torch.set_rng_state(s['rng'])
    return m.eval(),o

def stop(x,t):
    if t and t[-1]==2:return 'EOS'
    if len(raw(t))>=216:return 'bytes'
    if len(t)>=160:return 'tokens'
    if len(x)+len(t)>=256:return 'context'
    return None
@torch.inference_mode()
def rollout(m,x,seed,k=8,greedy=False):
    assert not m.training and len(x)<256
    rng=[torch.Generator().manual_seed(seed+i) for i in range(k)]
    seq=[[] for _ in rng]; logs=[[] for _ in rng]
    while True:
        active=[i for i,t in enumerate(seq) if not stop(x,t)]
        if not active:break
        logits=m(torch.tensor([x+seq[i] for i in active]))[:,-1]
        for i,z in zip(active,logits):
            c=int(z.argmax() if greedy else torch.multinomial(z.softmax(-1),1,generator=rng[i]))
            seq[i].append(c);logs[i].append(float(z.log_softmax(-1)[c]))
    return [dict(seed=seed+i,tokens=t,hex=raw(t).hex(),logp=logs[i],stop=stop(x,t)) for i,t in enumerate(seq)]

def advantage(scores):
    v=torch.as_tensor(scores,dtype=torch.float32).detach()/4
    assert v.ndim==1 and len(v)>1 and ((0<=v)&(v<=1)).all()
    return v-(v.sum()-v)/(len(v)-1)
def score(m,x,outputs):
    assert not m.training and x
    seq=[x+v['tokens'] for v in outputs]
    z,y=r.helpers['make_batch'](seq)
    y[:,:len(x)-1]=-100
    logp=-F.cross_entropy(m(z).transpose(1,2),y,reduction='none')
    return logp,y
def loss(m,group,scores):
    assert digest(m)==group['policy'] and len(scores)==len(group['outputs'])
    p,y=score(m,group['x'],group['outputs'])
    for i,v in enumerate(group['outputs']):
        assert y[i,y[i]!=-100].tolist()==v['tokens']
        assert torch.allclose(p[i,y[i]!=-100],torch.tensor(v['logp']),atol=.0001,rtol=0)
    return -(p.sum(1)*advantage(scores)).mean()

def combined_step(m,o,batch,groups=(),weight=.05):
    """Single-use update primitive. Call only after human review gates."""
    m.train()
    o.zero_grad(set_to_none=True)
    x,y=r.helpers['make_batch'](batch)
    ce=F.cross_entropy(m(x).flatten(0,1),y.flatten())
    ce.backward()
    params=list(m.parameters())
    def vector():return torch.cat([p.grad.flatten() for p in params])
    a=vector()
    m.eval()
    rng=torch.get_rng_state()
    pg=0.
    if groups:
        o.zero_grad(set_to_none=True)
        for group,scores in groups:
            value=loss(m,group,scores)/len(groups)
            value.backward()
            pg+=float(value.detach())
        b=vector()
        for p,v in zip(params,a.split([p.numel() for p in params])):
            p.grad.mul_(weight).add_(v.view_as(p))
    else:b=torch.zeros_like(a)
    assert torch.equal(rng,torch.get_rng_state())
    before=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True))
    after=float(vector().norm())
    for group in o.param_groups:group['lr']=3e-5
    o.step()
    return dict(ce=float(ce.detach()),pg=pg,ce_norm=float(a.norm()),pg_norm=float(b.norm()),
                cosine=float(F.cosine_similarity(a,b,0)) if groups else None,pre=before,post=after)
