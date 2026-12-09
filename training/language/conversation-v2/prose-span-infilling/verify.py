"""Prove each original target coordinate has exactly one loss."""
import json
from collections import Counter, defaultdict
import sys

from study import MASK, PARENT, ROOT, T, build, common, inputs, points, runner

def audit(locked):
    budget,schedule,selected=inputs(locked)
    a=[json.loads(s) for s in (PARENT/'A-LEDGER.jsonl').read_text().splitlines()]
    _,pieces,_=runner.tokenizer('A')
    specials=common.read(ROOT/'../data/tokenizer.json')['specials']
    assert specials['reserved_turn']==MASK and not pieces[MASK]
    counts=Counter()
    seen=set()
    documents=defaultdict(list)
    for k,(item,sel,ledger) in enumerate(zip(schedule,selected,a,strict=True),1):
        x,y,xr,yr=build(item,sel)
        assert (ledger['step'],ledger['lr'],ledger['byte_count'],ledger['source'])==(k,item['lr'],item['bytes'],item['source'])
        normal_x,normal_y=runner.batch('A',item)
        assert T.equal(x,normal_x)
        expected=normal_y.clone()
        extra=[]
        for r,i,j,l,h in sel:
            assert item['source']!='stair' and 1<=l<=i<j<h<=len(item['rows'][r][3])
            assert expected[r,i-1:j-1].ne(-100).all()
            expected[r,i-1:j-1]=-100
            row=item['rows'][r][3]
            target=b''.join(pieces[t] for t in row[i:j])
            left=b''.join(pieces[t] for t in row[l:i])
            right=b''.join(pieces[t] for t in row[j:h])
            assert left.decode() and target.decode() and right.decode()
            assert target not in left+right and 4<=j-i<=16
            extra.extend(row[i:j])
        assert T.equal(expected,y)
        for identity,offset,size,tokens in item['rows']:
            assert (identity,offset) not in seen and MASK not in tokens
            raw=b''.join(pieces[t] for t in tokens)
            assert len(raw)==size
            documents[identity].append((offset,raw))
            seen.add((identity,offset))
        filtered=y[y.ne(-100)].tolist()
        if sel:
            assert yr[yr.ne(-100)].tolist()==extra
            assert not yr.eq(MASK).any() and not yr.eq(2).any()
            for xx,yy in zip(xr,yr,strict=True):
                markers=xx.eq(MASK).nonzero().flatten().tolist()
                assert len(markers)==2 and yy.ne(-100).nonzero()[0].item()==markers[1]
                assert yy[xx.eq(0)].eq(-100).all()
        original=normal_y[normal_y.ne(-100)].tolist()
        assert Counter(filtered+extra)==Counter(original)
        assert int(normal_y.eq(2).sum())==int(y.eq(2).sum())
        assert len(original)==ledger['targets']
        counts.update(normal=len(filtered),restored=len(extra),eos=original.count(2),
                      bytes=item['bytes'],updates=1)
    provenance=common.read(PARENT/'PROVENANCE.json.gz')
    assert set(documents)==set(provenance)
    for identity,windows in documents.items():
        at=0
        fragments=[]
        for offset,raw in sorted(windows):
            assert offset==at
            at+=len(raw)
            fragments.append(raw)
        assert common.sha(b''.join(fragments))==provenance[identity]['text_sha']
    assert counts['normal']+counts['restored']==budget['targets']==6001409
    assert counts['eos']==162158 and counts['bytes']==20026673 and counts['updates']==5476
    return dict(counts,window_coordinates=len(seen))

def final():
    evidence=audit(True)
    assert evidence==common.read(ROOT/'TEACHER_AUDIT.json')
    ledger=[json.loads(r) for r in (ROOT/'B-LEDGER.jsonl').read_text().splitlines()]
    assert len(ledger)==5476 and sum(r['targets'] for r in ledger)==6001409
    _,schedule,selected=inputs()
    for k,(r,b,s) in enumerate(zip(ledger,schedule,selected,strict=True),1):
        assert (r['step'],r['lr'],r['targets'],r['restored'])==(k,b['lr'],sum(len(x[3])-1 for x in b['rows']),
            sum(j-i for _,i,j,_,_ in s))
    for k in points():
        state=runner.git_state('B',k)
        assert state['ledger']==ledger[:k] and state['optimizer_step']==state['cursor']==k
        assert all(int(p['step'])==k for p in state['optimizer']['state'].values())
        runner.restore('B',state)
    observed=common.read(ROOT/'RESUME.json')
    assert observed['step']==1819 and observed['digest']==ledger[1818]['digest']
    _,pieces,_=runner.tokenizer('A')
    for path in ROOT.glob('EVAL-*.json.gz'):
        for r in common.read(path):
            assert b''.join(pieces[t] for t in r['tokens']).hex()==r['rawBytesHex']
    print(evidence,'Git-only restoration and retained replay receipt verified.')

if __name__=='__main__':
    if '--preflight' in sys.argv:
        result=audit(False)
        common.save('TEACHER_AUDIT.json',result)
        print(result)
    else:
        final()
