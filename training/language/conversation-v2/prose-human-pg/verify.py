from policy import *
import subprocess
from checks import checks
@torch.no_grad()
def verify():
    plan=read(root/'PLAN.json')
    for f,h in plan['sha'].items():assert common.sha((base/f).read_bytes())==h,f
    for v in read(root/'ANCESTRY.json'):
        if v['ancestor']:subprocess.run(['git','merge-base','--is-ancestor',v['head'],'HEAD'],check=True)
    m,o=restore()
    sig=digest(m);rng=torch.get_rng_state()
    assert sig==plan['policy'] and not m.training and sha==plan['tokenizer']
    groups=read(root/'PILOT.json.gz')
    assert len(groups)==len(set(v['family'] for v in groups))==16
    assert len(read(root/'calibration.key.json')['mapping'])==16
    assert len(read(root/'pilot.key.json')['mapping'])==128
    assert len(set(v['family'] for v in read(root/'DEV.json')))==44
    counts=[0,0]
    for side,j,l,t in read(root/'CE-PROPOSAL.json.gz'):counts[side]+=len(t)-1
    assert counts==[20000,20000]
    worst=0.
    for j,g in enumerate(groups):
        assert g['policy']==sig and raw(g['x']).decode()==g['prompt']
        assert len(g['outputs'])==8
        p,y=score(m,g['x'],g['outputs'])
        for i,v in enumerate(g['outputs']):
            t=v['tokens']
            assert v['seed']==154000+8*j+i
            assert raw(t).hex()==v['hex'] and y[i,y[i]!=-100].tolist()==t
            assert stop(g['x'],t)==v['stop'] and not stop(g['x'],t[:-1]) and 2 not in t[:-1]
            worst=max(worst,float((p[i,y[i]!=-100]-torch.tensor(v['logp'])).abs().max()))
    assert worst<.0001,worst
    assert sig==digest(m) and torch.equal(rng,torch.get_rng_state())
    print('max_abs_logp_error',worst,'policy',sig)
if __name__=='__main__':
    verify()
    outs=[subprocess.check_output([sys.executable,'-B',str(root/'checks.py')]) for _ in range(2)]
    assert outs[0]==outs[1]
    print('toy replay only',outs[0].decode())
