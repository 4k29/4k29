"""Audit exact long repeated spans across selected prose records."""
from collections import Counter, defaultdict
import re

from study import ROOT,common,inputs,runner
from freeze import NORMALIZE,match_keys

def main():
    _,schedule=inputs()
    _,pieces,_=runner.tokenizer('A')
    prov=common.read(ROOT/'PROVENANCE.json.gz')
    raw=defaultdict(list)
    for update in schedule:
        if update['source']=='stair':
            continue
        for ident,offset,_,t in update['rows']:
            raw[ident].append((offset,b''.join(pieces[i] for i in t)))
    pairs=Counter()
    maps={}
    duplicate={}
    for ident,segs in sorted(raw.items()):
        norm=NORMALIZE(b''.join(x[1] for x in sorted(segs)).decode())
        for j in range(0,len(norm)-47,24):
            gram=norm[j:j+48]
            owner=maps.setdefault(gram,ident)
            if owner!=ident:
                pairs[(owner,ident)]+=1
    for (first,second),n in pairs.items():
        if n>=2:
            a,b=prov[first],prov[second]
            duplicate[first+'|'+second]=dict(count=n,same_family=a['family']==b['family'],source=[a['source'],b['source']])
    common.save('NEAR_OVERLAP.json',dict(prose_documents=len(raw),shared_sampled_48char_pairs=len(pairs),
        pairs_at_least_two=duplicate, scope='Casefolded, Unicode-normalized, whitespace removed. 48-character spans sampled every 24 normalized characters. Exact samples only; may miss shifted overlaps. Pair count is an audit, not an exclusion rule.'))
    print(len(raw),len(pairs),len(duplicate),flush=True)

if __name__=='__main__':
    main()
