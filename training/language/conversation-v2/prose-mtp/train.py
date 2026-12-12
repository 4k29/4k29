from mtp import *

def main():
    plan=read(root/'PLAN.json')
    for path,sha in plan['sha256'].items():
        assert common.sha((base/path).read_bytes())==sha,path
    schedule=read(parent/'SCHEDULE.json.gz')
    m,h,opt=setup()
    assert digest(m)==read(root/'PREFLIGHT.json')['init']
    ledger=[]
    rolling=root/'rolling.pt'
    if rolling.exists():
        state=torch.load(rolling,weights_only=True)
        assert state['plan_sha']==common.sha((root/'PLAN.json').read_bytes())
        m.load_state_dict(state['model'])
        h.load_state_dict(state['aux'])
        opt.load_state_dict(state['optimizer'])
        torch.set_rng_state(state['rng'])
        ledger=state['ledger']
    checkpoints=set(points+[plan['compute']])
    for i in range(len(ledger),len(schedule)):
        k=i+1
        ledger.append(step(m,h,opt,schedule[i],k))
        if k%50==0 or k in checkpoints:
            state=r.state('B',m,opt,k,ledger,read(parent/'BUDGET.json'))
            state['aux']=h.state_dict()
            r.write_pt('rolling.pt',state)
            save('LEDGER.json',ledger)
            print(k,ledger[-1],flush=True)
            if k in checkpoints:
                r.archive('B',k,state)
                save(f'GRAD-{k}.json',gradients(m,h,schedule[0]))

if __name__=='__main__':
    main()
