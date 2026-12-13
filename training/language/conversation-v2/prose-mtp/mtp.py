import sys, json, gzip, time, resource, hashlib, os, io
from pathlib import Path
import torch
from torch.nn import functional as F

root = Path(__file__).resolve().parent
base = root.parent
parent = base/'prose-long-budget'
sys.path.insert(0,str(base/'prose-tokenizer'))
import run as r
import common
common.ROOT = r.ROOT = root
r.SEED, r.DROPOUT_SEED = 140801,140802
read,save = common.read,common.save
points = read(parent/'BUDGET.json')['points']

def digest(model):
    return hashlib.sha256(b''.join(p.detach().numpy().tobytes() for p in model.parameters())).hexdigest()

def setup():
    m,opt = r.setup()
    rng = torch.get_rng_state()
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(148003)
        aux = torch.nn.Linear(320,320)
        m.initialize(aux)
    assert torch.equal(rng,torch.get_rng_state())
    opt.add_param_group(dict(params=aux.parameters()))
    return m,aux,opt

def forward(m,aux,x):
    hidden = []
    hook = m.norm.register_forward_hook(lambda module,args,h:hidden.append(h))
    try:
        first = m(x)
    finally:
        hook.remove()
    return first,F.linear(aux(hidden[0][:,:-1]),m.token.weight)

def losses(m,aux,item):
    x,y = r.batch('A',item)
    first,second = forward(m,aux,x)
    targets = y[:,1:]
    return (F.cross_entropy(first.flatten(0,1),y.flatten()),
            F.cross_entropy(second.flatten(0,1),targets.flatten()),
            int((y!=-100).sum()),int((targets!=-100).sum()),list(x.shape))

def step(m,aux,opt,item,k):
    wall,cpu = time.monotonic(),time.process_time()
    for group in opt.param_groups:
        group['lr']=item['lr']
    opt.zero_grad(set_to_none=True)
    a,b,n,q,shape = losses(m,aux,item)
    (a+.25*b).backward()
    params = list(m.parameters())+list(aux.parameters())
    norm = float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True))
    before=[p.detach().clone() for p in params]
    opt.step()
    delta=sum(float((p.detach()-old).square().sum()) for p,old in zip(params,before))**.5
    return dict(step=k,lr=item['lr'],L1=a.item(),L2=b.item(),targets=n,aux=q,shape=shape,
                norm=norm,clip=norm>1,delta=delta,seconds=time.monotonic()-wall,
                cpu=time.process_time()-cpu,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

def gradients(m,aux,item):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(148004)
        a,b,*_=losses(m,aux,item)
        named=list(m.named_parameters())+[('aux.'+k,v) for k,v in aux.named_parameters()]
        params=[p for _,p in named]
        one=torch.autograd.grad(a,params,retain_graph=True,allow_unused=True)
        two=torch.autograd.grad(b,params)
        result={}
        for group in ['all','shared','aux','token','position','norm']+[f'blocks.{i}' for i in range(8)]:
            aa=bb=ab=0.
            for (name,_),u,v in zip(named,one,two):
                if group=='all' or (group=='shared' and u is not None) or name.startswith(group+'.'):
                    bb+=float(v.square().sum())
                    if u is not None:
                        aa+=float(u.square().sum())
                        ab+=float((u*v).sum())
            result[group]=dict(L1=aa**.5,L2=bb**.5,weighted=.25*bb**.5,total=(aa+.5*ab+.0625*bb)**.5,
                               cosine=ab/(aa*bb)**.5 if aa*bb and group!='all' else None)
        result['clip_after']=min(1,result['all']['total'])
        assert all(result[g]['L2']>0 for g in ('token','blocks.0','aux'))
        return result

def preflight(schedule):
    m,h,opt=setup()
    assert digest(m)==digest(r.setup()[0])
    m.eval()
    x=torch.tensor([[1,50,73,84,92]])
    alt=torch.tensor([[1,50,98,99,100]])
    a,b=forward(m,h,x)
    c,d=forward(m,h,alt)
    assert torch.equal(a[:,:2],c[:,:2]) and torch.equal(b[:,:2],d[:,:2])
    assert torch.equal(a,m(x))
    m.train()
    grad=gradients(m,h,schedule[0])
    info=dict(init=digest(m),aux=digest(h),base_params=sum(p.numel() for p in m.parameters()),
              aux_params=sum(p.numel() for p in h.parameters()),grad=grad)
    info['benchmark']=[step(m,h,opt,schedule[i],i+1) for i in range(0,5400,450)]
    save('PREFLIGHT.json',info)
    print(info['grad']['all'],info['benchmark'][-1])

if __name__=='__main__':
    preflight(read(parent/'SCHEDULE.json.gz'))
