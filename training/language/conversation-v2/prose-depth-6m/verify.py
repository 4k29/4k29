"""Check the preserved teacher program, full states, and raw inference evidence."""
import hashlib
import sys

from study import PARENT, ROOT, common, inputs, records, runner, saves, witness

def verify(training_only=False):
    budget,schedule=inputs()
    steps=budget['points']
    assert hashlib.sha256((ROOT/'PLAN.json').read_bytes()).hexdigest()==(ROOT/'PLAN.sha256').read_text().split()[0]
    a=records(PARENT/'A-LEDGER.jsonl')
    b=records(ROOT/'B-LEDGER.jsonl')
    assert len(a)==len(b)==len(schedule)==5476
    names=('step','targets','nonpad','raw_positions','length','byte_count','cumulative','lr','cumulative_targets','source')
    for j,(left,right,batch) in enumerate(zip(a,b,schedule,strict=True),1):
        assert all(left[name]==right[name] for name in names),j
        x,y=runner.batch('B',batch)
        assert (j,int(y.ne(-100).sum()),int(x.ne(0).sum()),x.numel(),x.shape[1],batch['bytes'],batch['lr'])==tuple(
            right[name] for name in ('step','targets','nonpad','raw_positions','length','byte_count','lr'))
    assert sum(row['targets'] for row in b)==6001409
    assert b[-1]['cumulative']==20026673
    for arm,root,points,ledger,n in (
        ('A',PARENT,steps[1:],a,11225280),
        ('B',ROOT,saves(),b,18623040)
    ):
        before=runner.ROOT
        runner.ROOT=root
        try:
            for k in points:
                state=runner.git_state(arm,k)
                assert state['ledger']==ledger[:k] and state['cursor']==state['optimizer_step']==k
                assert state['plan_sha']==common.sha((root/'PLAN.json').read_bytes())
                assert state['tokenizer_sha']==runner.tokenizer(arm)[2]
                assert {int(p['step']) for p in state['optimizer']['state'].values()}=={k}
                assert sum(p.numel() for p in state['model'].values())==n
        finally:
            runner.ROOT=before
    evidence=common.read(ROOT/'RESUME.json')
    assert evidence['digest']==b[evidence['step']-1]['digest']
    if training_only:
        print('Shared schedule and 11 complete Git archives verified.')
        return
    witness()
    _,pieces,_=runner.tokenizer('A')
    keys=('id','prefix_bytes','gold_bytes','prefix','target')
    for k in steps:
        for ar,br,n in [
            (ROOT/f'EVAL-A-{k}-independent.json.gz',ROOT/f'EVAL-B-{k}-independent.json.gz',43),
            (PARENT/f'EVAL-A-{k}-independent.json.gz',ROOT/f'EVAL-B-{k}-regression-independent.json.gz',43),
            (PARENT/f'EVAL-A-{k}.json.gz',ROOT/f'EVAL-B-{k}.json.gz',73),
        ]:
            a_eval,b_eval=map(common.read,(ar,br))
            assert len(a_eval)==len(b_eval)==n
            for left,right in zip(a_eval,b_eval,strict=True):
                assert all(left[name]==right[name] for name in keys)
                for row in (left,right):
                    payload=b''.join(pieces[t] for t in row['tokens'])
                    assert payload.hex()==row['rawBytesHex']
                    assert len(payload)==row['generated_bytes']
                    assert row['stop']!='EOS' or row['tokens'][-1]==2
    print('Shared schedule, 11 Git-only checkpoints, deterministic resume and full output bytes verified.')

if __name__=='__main__':
    verify(training_only='--training-only' in sys.argv)
