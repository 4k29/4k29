from train import *
from pre import check
from select_neg import collect
def digest(m,o):
    h=hashlib.sha256()
    for p in m.parameters():h.update(p.detach().numpy().tobytes())
    for state in o.state.values():
        for v in state.values():h.update(v.numpy().tobytes())
    h.update(torch.get_rng_state().numpy().tobytes())
    return h.hexdigest()
def replay():
    items,neg,p=locked()
    m,o=restore('B',181)
    k=next(i for i in range(181,272) if p[i])
    for i in range(181,k+1):
        row=step(m,o,items[i],[neg[j] for j in p[i]])
        target=read(root/'B-ledger.json')[i]
        for key in ['ce','ul','delta','norm']:assert abs(row[key]-target[key])<.001
    print(digest(m,o))
if __name__=='__main__':
    if len(sys.argv)>1:replay();sys.exit()
    check()
    items,neg,p=locked()
    assert sorted(sum(p,[]))==list(range(len(neg)))
    assert len(set(v['family'] for v in neg))==len(neg)
    for v in neg:
        w=v.copy()
        assert collect(w)=='candidate' and v['idx']==w['idx']
    pool=read(parent/'SCHEDULE.json.gz')
    seen=set()
    for b in items:
        for doc,pos,size,t,j,i in b['rows']:
            assert (j,i) not in seen
            seen.add((j,i))
            a=pool[j]['rows'][i]
            assert [doc,pos]==a[:2] and t==a[3][:len(t)] and size==len(raw(t))
    for arm in 'AB':
        ledger=read(root/f'{arm}-ledger.json')
        assert len(ledger)==len(items)==364
        assert sum(v['targets'] for v in ledger)==400000
        for j,(v,b) in enumerate(zip(ledger,items)):
            assert v['targets']==sum(len(a[3])-1 for a in b['rows'])
            assert v['n']==(sum(len(neg[i]['idx']) for i in p[j]) if arm=='B' else 0)
        for k in [91,181,272,364]:
            s=r.git_state(arm,k)
            assert s['cursor']==k and s['ledger']==ledger[:k] and s['tokenizer_sha']==sha
            assert s['plan_sha']==common.sha((root/'PLAN.json').read_bytes())
            assert all(int(v['step'])==5476+k for v in s['optimizer']['state'].values())
            del s
    for v in read(root/'ANCESTRY.json'):
        subprocess.run(['git','merge-base','--is-ancestor',v['head'],'HEAD'],check=True)
    a,b=[subprocess.check_output([sys.executable,'-B',__file__,'child']) for _ in range(2)]
    assert a==b
    print(a.decode())
