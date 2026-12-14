from ul import *
def locked():
    plan=read(root/'PLAN.json')
    for f,sig in plan['sha'].items():
        assert common.sha((base/f).read_bytes())==sig,f
    return read(root/'CE.json.gz'),read(root/'NEG.json.gz'),plan['placement']
if __name__=='__main__':
    items,neg,place=locked()
    points=list(map(int,read(root/'POINTS.json')))
    for arm in 'AB':
        m,o=restore()
        ledger=[]
        for k,item in enumerate(items,1):
            rows=[neg[i] for i in place[k-1]] if arm=='B' else []
            ledger.append(step(m,o,item,rows))
            if k%20==0:print(arm,k,flush=True)
            if k in points:
                s=r.state(arm,m,o,k,ledger,dict(tokenizers=[sha,sha]))
                s.update(optimizer_step=5476+k)
                r.archive(arm,k,s)
                save(arm+'-ledger.json',ledger)
                print('saved',arm,k,flush=True)
