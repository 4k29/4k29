"""Use the same reference targets under opt-in prior-history controls."""
from study import ROOT, common, inputs, runner

def fixed_cases():
    panel=common.read(ROOT.parent/'prose-document-context/DIAG-INDEPENDENT.json')
    cases=[dict(id=r['id'],panel='old-context',gold=r['gold'],bytes=len(bytes.fromhex(r['gold_bytes'])),
               history={m:r['prefix'] if m=='normal' else r[m] for m in ('normal','short','other')}) for r in panel]
    enc,_,_=runner.tokenizer('A')
    new=[r for r in common.read(ROOT/'DEV.json') if r['panel']=='independent']
    for row in new:
        a=row['prefix']
        b,c=row['gold'].split('。',1)
        b+='。'
        gold=enc(c)
        alternatives=[r for r in new if r['id']!=row['id'] and len(enc(r['prefix']+b))+1+len(gold)<=257]
        alternate=min(alternatives,key=lambda r:(abs(len(enc(r['prefix']+b))-len(enc(a+b))),r['id']))
        history={m:[1]+enc(p) for m,p in (('normal',a+b),('short',b),('other',alternate['prefix']+b))}
        assert all(len(p)+len(gold)<=257 for p in history.values())
        cases.append(dict(id=row['id'],panel='independent-context',gold=gold,bytes=len(c.encode()),
                          history=history,replacement_id=alternate['id']))
    return cases

@runner.torch.inference_mode()
def main():
    b,_=inputs()
    data=fixed_cases()
    for k in b['points']:
        if (ROOT/f'DIAG-{k}.json.gz').is_file():
            continue
        model=runner.restore('A',runner.git_state('A',k))[0] if k else runner.setup()[0]
        model.eval()
        out=[]
        for row in data:
            g=row['gold']
            out.append(dict(**row,logp={m:runner.score(model,p,g) for m,p in row['history'].items()},
                   positions={m:len(p)-1 for m,p in row['history'].items()},
                   overlap={m:len(set(p)&set(g)) for m,p in row['history'].items()}))
        common.save(f'DIAG-{k}.json.gz',out)

if __name__=='__main__':
    main()
