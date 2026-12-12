from mtp import *
import subprocess
plan=read(root/'PLAN.json')
for path,sha in plan['sha256'].items():
    assert common.sha((base/path).read_bytes())==sha,path
a=list(map(json.loads,(parent/'A-LEDGER.jsonl').read_text().splitlines()))
b=read(root/'LEDGER.json')
assert len(a)==len(b)==5476
for u,v in zip(a,b):
    assert all(u[key]==v[key] for key in ['lr','step','targets'])
    assert u['length']==v['shape'][1] and u['raw_positions']==v['shape'][0]*v['shape'][1]
    assert v['aux']==v['targets']-v['shape'][0]
assert sum(v['aux'] for v in b)==5821632
for k in points[1:]+[plan['compute']]:
    s=r.git_state('B',k)
    assert s['cursor']==k and s['ledger']==b[:k]
    assert all(int(slot['step'])==k for slot in s['optimizer']['state'].values())
    assert s['tokenizer_sha']==r.tokenizer('A')[2]
    m,h,opt=setup()
    m.load_state_dict(s['model'])
    h.load_state_dict(s['aux'])
    opt.load_state_dict(s['optimizer'])
    m.eval()
    bare=r.Decoder(m.config).eval()
    bare.load_state_dict(m.state_dict())
    x=torch.tensor([[1,71,98,75]])
    with torch.no_grad():
        first,second=forward(m,h,x)
        assert torch.equal(first,bare(x))
        other,aux=forward(m,h,torch.tensor([[1,71,99,80]]))
        assert torch.equal(first[:,:2],other[:,:2]) and torch.equal(second[:,:2],aux[:,:2])
        pieces=r.tokenizer('A')[1]
        assert r.generate(m,x[0].tolist(),pieces,216)['tokens']==r.generate(bare,x[0].tolist(),pieces,216)['tokens']
    del s,m,h,opt,bare
for row in read(root/'ANCESTRY.json'):
    subprocess.run(['git','merge-base','--is-ancestor',row['head'],'HEAD'],check=True)
print('Verified ledger, full Git states, causal and decoder compatibility checks.')
