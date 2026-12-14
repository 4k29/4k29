from decode import *
def check():
    z=torch.tensor([[1000.,-1000.,1.],[-1000.,1.,3.],[2.,0.,1.]],dtype=torch.float64,requires_grad=True)
    y=torch.zeros(3,dtype=torch.long)
    loss=ul(z,y)
    ref=(torch.logsumexp(z,1)-torch.logsumexp(z[:,1:],1)).mean()
    assert torch.allclose(loss,ref)
    g=torch.autograd.grad(loss,z)[0]
    assert g.isfinite().all() and g[0,0]>0 and g[2,0]>0
    m,o=restore()
    m.eval()
    x=torch.tensor([[1,31,48,65,17]])
    assert torch.equal(m(x)[:,:3],m(torch.tensor([[1,31,48,17,34]]))[:,:3])
    assert sum(p.numel() for p in m.parameters())==11225280
    a=read(root/'CE.json.gz')[0]
    bx,by=r.batch('A',a)
    for i,row in enumerate(a['rows']):
        t=row[3]
        assert bx[i,:len(t)-1].tolist()==t[:-1] and by[i,:len(t)-1].tolist()==t[1:] and by[i,len(t)-1:].eq(-100).all()
    prompts=[row[3][:18] for row in a['rows'][:3]]
    assert all(v['tokens']==gen(m,x,n=16)['tokens'] for v,x in zip(many(m,prompts,cap=16),prompts))
    reference=r.helpers['update'](m,o,bx,by,3e-5)
    m2,o2=restore()
    test=step(m2,o2,a,[])
    assert reference['loss']==test['ce'] and all(torch.equal(p,q) for p,q in zip(m.parameters(),m2.parameters()))
    print('verified',test)
if __name__=='__main__':check()
