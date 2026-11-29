"""Materialize a verified durable state as the frozen runner's rolling input."""
import json
import sys
import time
from train_weights import ROOT,config,load_state,ratio,state_file,sha

def main(arm,step):
    plan,_,_=config()
    folder=ROOT/'artifacts'/f'{arm}-{step}'
    saved=load_state(folder,git_only=True)
    assert saved['cursor']==saved['optimizer_step']==step
    assert saved['plan_sha']==sha(ROOT/'PLAN.json')
    path=ROOT/f'{arm}-LEDGER.jsonl'
    existing=[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
    led=saved['ledger']
    assert existing[:min(len(existing),len(led))]==led[:len(existing)]
    if len(existing)>len(led):
        (ROOT/f'rollback-{arm}-{time.time_ns()}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in existing[len(led):]))
    path.write_text(''.join(json.dumps(r)+'\n' for r in led))
    m,o=ratio['restore']('A',saved)
    state_file(ROOT/'rolling'/arm,m,o,step,led,plan)

if __name__=='__main__':main(sys.argv[1],int(sys.argv[2]))
