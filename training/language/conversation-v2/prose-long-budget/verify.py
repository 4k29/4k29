"""Verify frozen inputs, optimizer receipts, Git-only state and evaluation bytes."""
import json
from audit import calc
from study import ROOT, common, inputs, runner

def main():
    budget,schedule=inputs()
    calc()
    _,pieces,_=runner.tokenizer('A')
    rows=[json.loads(line) for line in (ROOT/'A-LEDGER.jsonl').read_text().splitlines()]
    assert len(rows)==budget['updates']
    for k,(row,item) in enumerate(zip(rows,schedule,strict=True),1):
        assert (row['step'],row['targets'],row['byte_count'],row['lr'],row['cumulative_targets'],row['source'])==(
          k,sum(len(r[3])-1 for r in item['rows']),item['bytes'],item['lr'],item['cumulative_targets'],item['source'])
    for k in budget['points'][1:]:
        state=runner.git_state('A',k)
        assert state['ledger']==rows[:k] and state['cursor']==state['optimizer_step']==k
        assert {int(p['step']) for p in state['optimizer']['state'].values()}=={k}
        model,_=runner.restore('A',state)
        assert sum(p.numel() for p in model.parameters())==11225280
    witness=common.read(ROOT/'RESUME.json')
    assert witness['step']==budget['points'][3]+1 and witness['digest']==rows[witness['step']-1]['digest']
    for suffix in ('','-independent'):
        left=common.read(ROOT/f"EVAL-A-0{suffix}.json.gz")
        for k in budget['points']:
            right=common.read(ROOT/f"EVAL-A-{k}{suffix}.json.gz")
            if suffix:
                assert len(right)==43
            for a,b in zip(left,right,strict=True):
                assert all(a[x]==b[x] for x in ('id','prefix_bytes','gold_bytes','prefix','target'))
                assert b''.join(pieces[t] for t in b['tokens']).hex()==b['rawBytesHex']
    print('Byte coordinates, ledger, five complete Git archives and replay verified.')

if __name__=='__main__':
    main()
