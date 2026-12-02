"""Audit checkpoint provenance, paired byte schedules, and output bytes."""
from run import *

def ledger(arm):
    return [json.loads(x) for x in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]

class FixedLogits:
    def __init__(self, token=None):
        self.token=token

    def __call__(self, x):
        out=torch.zeros((*x.shape,3997))
        if self.token is not None:
            out[:,:,self.token]=1
        return out

def evaluation_invariants():
    for arm in 'AB':
        _,pieces,_=tokenizer(arm)
        piece=next(i for i,p in enumerate(pieces) if len(p)>1)
        result=generate(FixedLogits(piece),[1],pieces,1)
        assert result['stop']=='byte_overshoot' and result['tokens']==[piece]
        assert result['rawBytesHex']==pieces[piece].hex()
        assert not generate(FixedLogits(261),[1],pieces,1)['strictUtf8']
        assert generate(FixedLogits(2),[1],pieces,5)['stop']=='EOS'
        context=generate(FixedLogits(38),[1]*255,pieces,5)
        assert context['stop']=='context' and context['tokens']==[38]
    logits=score(FixedLogits(),[1],[38,16])
    assert math.isclose(-sum(logits)/(2*math.log(2)),math.log2(3997),abs_tol=2e-6)

def main():
    evaluation_invariants()
    budget,schedule=inputs()
    assert schedule[-1]['cumulative']==budget['bytes']
    for arm in 'AB':
        idx=3 if arm=='A' else 4
        enc,pieces,sha_value=tokenizer(arm)
        model,_=setup()
        assert sum(p.numel() for p in model.parameters())==11_225_280
        journal=ledger(arm)
        assert len(journal)==budget['updates']==len(schedule)
        for k,(b,r) in enumerate(zip(schedule,journal,strict=True),1):
            assert r['step']==k and b['cumulative']==r['cumulative']
            assert b['bytes']==r['byte_count'] and b['lr']==r['lr']
            assert sum(len(row[idx])-1 for row in b['rows'])==r['targets']
            assert math.isfinite(r['norm']) and math.isfinite(r['loss'])
        for old in sorted(ROOT.glob(f'DISCARDED-{arm}-*.json')):
            for row in read(old):
                retained=journal[row['step']-1]
                assert all(retained[k]==v for k,v in row.items() if k not in {'seconds','cpu','rss_kib'})
        for k in budget['points'][2:]:
            saved=git_state(arm,k)
            assert saved['optimizer_step']==k and saved['cursor']==k
            assert saved['ledger']==journal[:k]
            assert saved['tokenizer_sha']==sha_value and saved['config']==CONFIG
            assert saved['plan_sha']==sha((ROOT/'PLAN.json').read_bytes())
            assert {int(x['step']) for x in saved['optimizer']['state'].values()}=={k}
        resumed=read(ROOT/f'RESUME-{arm}.json')
        assert resumed['step']==budget['points'][2]+1
        assert resumed['digest']==journal[resumed['step']-1]['digest']
        for k in budget['points']:
            for suffix in ('','-independent') if k==budget['updates'] else ('',):
                cases=read(ROOT/f'EVAL-{arm}-{k}{suffix}.json.gz')
                for r in cases:
                    assert b''.join(pieces[t] for t in r['prefix']).hex()==r['prefix_bytes']
                    assert b''.join(pieces[t] for t in r['target']).hex()==r['gold_bytes']
                    assert b''.join(pieces[t] for t in r['tokens']).hex()==r['rawBytesHex']
                    assert len(r['tokens']) <= 160 and len(r['prefix'])+len(r['tokens'])<=256
                    assert r['stop']!='EOS' or r['tokens'][-1]==2
                    if r['stop'].startswith('byte_'):
                        cap=96 if r['panel'] in {'caption','boundary'} else 216
                        assert r['generated_bytes']-len(pieces[r['tokens'][-1]])<cap<=r['generated_bytes']
    for k in budget['points']:
        a,b=[read(ROOT/f'EVAL-{arm}-{k}.json.gz') for arm in 'AB']
        keys=('id','panel','prefix_bytes','gold_bytes')
        assert [[r[x] for x in keys] for r in a]==[[r[x] for x in keys] for r in b]
    a,b=[read(ROOT/f'EVAL-{arm}-{budget["updates"]}-independent.json.gz') for arm in 'AB']
    assert len(a)==len(b)==32
    assert [(r['id'],r['prefix_bytes'],r['gold_bytes']) for r in a]==[(r['id'],r['prefix_bytes'],r['gold_bytes']) for r in b]
    print('Verified both byte-aligned ledgers, six Git-only states, resume digests and exact raw bytes.')

if __name__=='__main__':main()
