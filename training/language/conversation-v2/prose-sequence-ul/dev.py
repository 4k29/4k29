from ul import *
import unicodedata
def norm(s):return ''.join(unicodedata.normalize('NFKC',s).lower().split())
def grams(s):
    a=norm(s)
    return {a[i:i+20] for i in range(len(a)-19)}
pool=read(parent/'DEV-CANDIDATES.json.gz')
known=set()
for path in base.glob('prose-*/DEV.json'):
    if path.parent!=root:known.update(grams(path.read_text()))
fam={norm(v['family'].split('|')[-1]) for v in read(parent/'PROVENANCE.json.gz').values()}
candidates={i:v for i,v in enumerate(pool) if norm(v['title']) not in fam and not grams(v['prefix']+v['gold'])&known}
g={s:i for i,v in candidates.items() for s in grams(v['prefix']+v['gold'])}
bad=set()
for batch in read(parent/'SCHEDULE.json.gz'):
    for doc,_,_,t,*rest in batch['rows']:
        bad.update(g[s] for s in grams(raw(t).decode()) if s in g)
for i,v in candidates.items():
    if i not in bad:print(i,v['prefix'][:17])
ids=[88,92,97,102,108,112,115,117,124,125,126,130,132,134,136,143,145,147,156,160,175,177,185,191,193,201,203,217,226,230,234,264,266,268,273,281,286,291,308,326,353,356,369,427,433]
assert set(ids)<=set(candidates)-bad
save('DEV.json',[pool[i] for i in ids])
