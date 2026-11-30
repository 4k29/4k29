"""Measure the frozen diagnostic batch on the inherited CE controls."""
from train_signal import ROOT,OLD,config,diagnostic,load_state,ratio
from weights import save

if __name__=='__main__':
    _,schedule,blocks=config()
    first=min(map(int,blocks))
    for step in (1959,2935):
        s=load_state(OLD/'artifacts'/f'B-{step}',git_only=True)
        m,_=ratio['restore']('A',s)
        save(ROOT/f'GRAD-A-{step}.json',diagnostic(m,schedule[first-986],blocks[str(first)]))
