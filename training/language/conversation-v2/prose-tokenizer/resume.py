"""Materialize a Git-only checkpoint at a missing local training journal."""
from run import *

def main(arm,k):
    budget,_=inputs()
    if arm not in 'AB' or k not in budget['points'][2:]:
        raise ValueError('Select a stored arm and checkpoint update')
    cache=f'rolling/{arm}.pt'
    if output(cache).exists():
        raise FileExistsError(cache)
    saved=git_state(arm,k)
    if saved['cursor']!=k or saved['optimizer_step']!=k:
        raise ValueError('Optimizer cursor mismatch')
    restore(arm,saved)
    write_pt(cache,saved)
    print(f'{arm} local state restored at {k}; run.py train resumes this arm')

if __name__=='__main__':main(sys.argv[1],int(sys.argv[2]))
