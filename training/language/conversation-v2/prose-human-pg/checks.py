from policy import *
from gate import validate,compare,fields
def checks():
    assert advantage([2,2,2]).eq(0).all()
    assert torch.allclose(advantage([0,2,4]),torch.tensor([-.75,0.,.75]))
    assert compare([0,1,2],[0,1,2])['qwk']==1
    assert compare([0,0],[0,0])['qwk'] is None
    key=dict(panel='x',mapping={'item':0})
    fixture=dict(panel='x',id='R000',answers={'item':dict(**dict.fromkeys(fields,'?'),note='')})
    validate(fixture,key)
    fixture['answers'].clear()
    try:validate(fixture,key)
    except ValueError:pass
    else:raise AssertionError()
    assert stop([1],[2])=='EOS' and stop([1],[6]*160)=='tokens'
    assert stop([1]*255,[6])=='context'
    t=max(range(len(parts)),key=lambda i:len(parts[i]))
    n=math.ceil(216/len(parts[t]))
    assert not stop([1],[t]*(n-1)) and stop([1],[t]*n)=='bytes'
    torch.manual_seed(23)
    # Toy decoder only. No actual text, rating file or research model is used.
    m=r.Decoder(dict(vocabulary=24,context=16,dim=16,heads=2,hidden=32,dropout=.1,layers=1)).eval()
    o=torch.optim.AdamW(m.parameters(),weight_decay=.05)
    x=[1,7,9]
    out=[dict(tokens=[11,2]),dict(tokens=[12,13,14])]
    p,y=score(m,x,out)
    assert y.tolist()==[[-100,-100,11,2,-100],[-100,-100,12,13,14]]
    assert p[y==-100].eq(0).all()
    for i,v in enumerate(out):v['logp']=p[i,y[i]!=-100].detach().tolist()
    group=dict(x=x,outputs=out,policy=digest(m))
    # The same left context produces identical logits for both next actions.
    z=m(torch.tensor([x]))[0,-1]
    for i,v in enumerate(out):assert abs(float(z.detach().log_softmax(0)[v['tokens'][0]])-v['logp'][0])<1e-5
    a=torch.zeros(2,requires_grad=True)
    (-(advantage([4,0])*a.log_softmax(0)).mean()).backward()
    assert a.grad[0]<0<a.grad[1]
    stats=combined_step(m,o,[[1,6,8,2],[1,15,2]],[(group,[4,0])])
    assert stats['post']<=1.00001 and stats['pg_norm']>0
    assert all(int(v['step'])==1 for v in o.state.values())
    try:loss(m,group,[4,0])
    except AssertionError:pass
    else:raise AssertionError('stale policy')
    print(digest(m))
if __name__=='__main__':checks()
