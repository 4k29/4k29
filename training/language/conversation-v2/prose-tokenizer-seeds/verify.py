"""Verify matching real update shapes and checkpoint lineage, using Git alone for states."""
import json
from study import ROOT,AB,C,common,runner,configure,inputs,tokenizer

def read_log(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

def main():
    for arm in 'ABC':
        configure(arm)
        budget,schedule=inputs(arm)
        name='B' if arm=='C' else arm
        oldpath=C if arm=='C' else AB
        old=read_log(oldpath/f'{name}-LEDGER.jsonl')
        new=read_log(ROOT/f'{arm}-LEDGER.jsonl')
        assert len(old)==len(new)==len(schedule)==1794
        _,pieces,digest=tokenizer(arm)
        for before,after,scheduled in zip(old,new,schedule,strict=True):
            for key in ('step','targets','nonpad','raw_positions','length','byte_count','cumulative','lr'):
                assert before[key]==after[key],(arm,after['step'],key)
            assert scheduled['bytes']==after['byte_count']
        for file in ROOT.glob(f'DISCARDED-{arm}-*.json'):
            for row in common.read(file):
                assert all(new[row['step']-1][k]==v for k,v in row.items() if k not in {'seconds','cpu','rss_kib'})
        for k in (897,1347,1794):
            state=runner.git_state(arm,k)
            assert state['tokenizer_sha']==digest and state['cursor']==state['optimizer_step']==k
            assert state['ledger']==new[:k] and state['config']==runner.CONFIG
            assert state['plan_sha']==common.sha((ROOT/'PLAN.json').read_bytes())
            assert {int(s['step']) for s in state['optimizer']['state'].values()}=={k}
        witness=common.read(ROOT/f'RESUME-{arm}.json')
        assert witness['step']==898 and witness['digest']==new[897]['digest']
        for k in (0,448,897,1347,1794):
            for suffix in (('', '-independent') if k==1794 else ('',)):
                rows=common.read(ROOT/f'EVAL-{arm}-{k}{suffix}.json.gz')
                original=common.read(oldpath/f'EVAL-{name}-{k}{suffix}.json.gz')
                cols=('id','prefix_bytes','gold_bytes')
                assert [[r[key] for key in cols] for r in rows]==[[r[key] for key in cols] for r in original]
                for r in rows:
                    for field,key in [('prefix','prefix_bytes'),('target','gold_bytes'),('tokens','rawBytesHex')]:
                        assert b''.join(pieces[t] for t in r[field]).hex()==r[key]
    for label in ('old','new'):
        cases=[common.read(ROOT/f'PROBE-{a}-{label}.json.gz') for a in 'ABC']
        keys=('id','history','raw')
        assert all([[r[k] for k in keys] for r in rows]==[[r[k] for k in keys] for r in cases[0]] for rows in cases)
        assert all(len(r['logp'])==3997 for rows in cases for r in rows)
    print('Matched prior schedules and raw inputs, nine complete Git-only states, exact resume digests.')

if __name__=='__main__': main()
