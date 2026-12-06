from setup_study import ROOT, OLD, common, runner

def main():
    prior=ROOT.parent/'prose-document-context'
    pool=common.read(prior/'SHORTLIST.json.gz')
    rows=[]
    labels={
      'causal':[67,73,121,136,163],
      'procedure':[45,52,77,128,198,211],
      'contrast':[38,93,131,133,146,148],
      'reference':[64,97,102,134,154,194],
      'development':[61,76,118,143,188,196,204],
      'descriptive':[72,123,151,152,156,175,207,209]}
    for label,indices in labels.items():
        rows.extend(dict(pool[i],relation=label,shortlist_index=i) for i in indices)
    used={r['family'] for r in common.read(prior/'DEV.json') if 'family' in r}
    assert len({r['family'] for r in rows})==len(rows) and all(r['family'] not in used for r in rows)
    enc,pieces,_=runner.tokenizer('A')
    for r in rows:
        a,b=r['prefix'].encode(),r['gold'].encode()
        x,y,_=runner.boundary(enc,a,b)
        assert len(b)<=216 and len(x)+len(y)<=257
        assert b''.join(pieces[t] for t in y)==b
    old=[r for r in common.read(OLD/'DEV.json') if r['panel']!='independent']
    common.save('DEV.json',old+rows)
if __name__=='__main__':
    main()
