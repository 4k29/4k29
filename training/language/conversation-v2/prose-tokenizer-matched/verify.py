"""Validate matched raw inputs, full Git states, and the C evidence."""
import json
from study import *

def main():
    budget,schedule=runner.inputs()
    parent=common.read(PARENT/'SCHEDULE.json.gz')
    baseline=common.read(PARENT/'BUDGET.json')
    assert budget['points']==baseline['points'] and budget['bytes']==baseline['bytes']
    _,pieces,digest=load_tokenizer('B')
    assert len(pieces)==3997 and pieces[6:262]==[bytes([i]) for i in range(256)]
    assert all(not p for p in pieces[:6])
    train=common.read(PARENT/'TRAIN.json.gz')
    ledger=[json.loads(line) for line in (ROOT/'B-LEDGER.jsonl').read_text().splitlines()]
    assert len(ledger)==len(schedule)==len(parent)==budget['updates']
    total=0
    for idx,(c,b,row) in enumerate(zip(schedule,parent,ledger,strict=True),1):
        assert {k:v for k,v in c.items() if k!='rows'}=={k:v for k,v in b.items() if k!='rows'}
        assert row['step']==idx and row['lr']==c['lr'] and row['byte_count']==c['bytes']
        assert all(row[:4]==base[:4] for row,base in zip(c['rows'],b['rows'],strict=True))
        for key,offset,size,_,seq in c['rows']:
            original=train[key]['text'].encode()[offset:offset+size]
            assert seq[0]==1 and 0 not in seq and 2 not in seq[1:-1]
            assert b''.join(pieces[t] for t in seq)==original
        targets=sum(len(r[4])-1 for r in c['rows'])
        assert targets==row['targets']
        total+=targets
    assert total==budget['B_teachers']
    for discard in sorted(ROOT.glob('DISCARDED-B-*.json')):
        for r in common.read(discard):
            assert all(ledger[r['step']-1][k]==v for k,v in r.items() if k not in {'seconds','cpu','rss_kib'})
    for k in budget['points'][2:]:
        state=runner.git_state('B',k)
        assert state['cursor']==state['optimizer_step']==k
        assert state['config']==runner.CONFIG and state['tokenizer_sha']==digest
        assert state['ledger']==ledger[:k]
        assert {int(x['step']) for x in state['optimizer']['state'].values()}=={k}
    witness=common.read(ROOT/'RESUME-B.json')
    assert witness['digest']==ledger[witness['step']-1]['digest']
    files=[f'EVAL-B-{k}.json.gz' for k in budget['points']]+[f"EVAL-B-{budget['updates']}-independent.json.gz"]
    for name in files:
        actual=common.read(ROOT/name)
        archived=common.read(PARENT/name)
        assert [(r['id'],r['prefix_bytes'],r['gold_bytes']) for r in actual]==[
            (r['id'],r['prefix_bytes'],r['gold_bytes']) for r in archived]
        for row in actual:
            assert b''.join(pieces[t] for t in row['tokens']).hex()==row['rawBytesHex']
            assert b''.join(pieces[t] for t in row['prefix']).hex()==row['prefix_bytes']
            assert b''.join(pieces[t] for t in row['target']).hex()==row['gold_bytes']
    print('Matched updates, teacher bytes, 3 Git-only states, resume digest, and evaluation inputs.')

if __name__=='__main__':
    main()
