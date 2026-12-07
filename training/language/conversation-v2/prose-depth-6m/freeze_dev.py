"""Isolate unseen references from unused already acquired article families."""
import re
import unicodedata
from study import ROOT,BASE,PARENT,common,runner

def norm(text):
    return ''.join(unicodedata.normalize('NFKC',text).casefold().replace('_',' ').split())

def family(text):
    return norm(text.split('|')[-1].removeprefix('ind:'))

def grams(text,width=20):
    return (text[i:i+width] for i in range(len(text)-width+1))

def main():
    specs=(('prose-document-context/SHORTLIST.json.gz',(8,15,42,60,87,99,100,112,140,144,158,176,179,181,182,189,191,201,205,213)),
           ('prose-long-budget/DEV-CANDIDATES.json.gz',(2,4,6,7,8,13,25,26,29,32,49,70,72,122,215,275,344,349,376,381,385,419,424)))
    raw=[dict(common.read(BASE/path)[i],acquisition_path=path) for path,indices in specs for i in indices]
    prior={family(r.get('family') or r['id']) for folder in ('prose-long-budget','prose-discourse','prose-document-context')
           for r in common.read(BASE/folder/'DEV.json')}
    names={family(r['family']):r['id'] for r in raw}
    assert len(names)==len(raw) and not names.keys()&prior
    checks={g:r['id'] for r in raw for g in grams(norm(r['prefix']+r['gold']))}
    rejected={}
    exact={common.sha(norm(r['prefix']+r['gold']).encode()):r['id'] for r in raw}
    def inspect(text,fam):
        if family(fam) in names:
            rejected[names[family(fam)]]='family'
        for g in grams(norm(text)):
            if g in checks:
                rejected[checks[g]]='20chars'
        digest=common.sha(norm(text).encode())
        if digest in exact:
            rejected[exact[digest]]='exact'
    for row in common.source():
        if row['source']!='stair':
            inspect(row['text'],row['family'])
    prov=common.read(PARENT/'PROVENANCE.json.gz')
    for row in prov.values():
        if row['source']=='wiki202311':
            inspect(row['text'],row['family'])
    for row in common.read(BASE/'prose-tokenizer/VOCAB_INDEX.json'):
        n=family(row['family'])
        if n in names:
            rejected[names[n]]='previous-vocab-family'
    kept=[]
    enc,pieces,_=runner.tokenizer('A')
    for row in raw:
        if row['id'] in rejected:
            continue
        a,b=row['prefix'].encode(),row['gold'].encode()
        x,y,_=runner.boundary(enc,a,b)
        assert len(b)<=216 and len(x)+len(y)<=257
        assert b''.join(pieces[i] for i in x)==a and b''.join(pieces[i] for i in y)==b
        kept.append(row)
    assert len(kept)>=40,(len(kept),rejected)
    regular=[r for r in common.read(PARENT/'DEV.json') if r['panel']!='independent']
    common.save('DEV.json',regular+kept)
    common.save('DEV_AUDIT.json',dict(available=len(raw),accepted=len(kept),excluded=rejected,
       source='Japanese Wikipedia fixed article revisions or 2023-11 snapshot; previously acquired unused evaluation families',
       matches='Canonical certified non-caption TRAIN and PR144 Wikipedia expansion by article/family and normalized exact 20-character substring, historical selected panels and B tokenizer vocabulary family index. No exhaustive semantic paraphrase or historical vocabulary provenance coverage.'))
    print(len(kept),rejected)

if __name__=='__main__':
    main()
