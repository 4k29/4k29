from mtp import *
import collections,unicodedata,subprocess
enc,pieces,sha=r.tokenizer('A')
pool=read(parent/'DEV-CANDIDATES.json.gz')
ids=[311,318,320,324,325,328,329,331,340,345,350,351,354,363,365,366,367,368,370,372,374,375,377,378,380,386,389,390,391,393,394,397,398,400,405,406,416,417,425,440,445,446,448,436,438]
dev=[pool[i] for i in ids]
def norm(s):
    return ''.join(unicodedata.normalize('NFKC',s).lower().split())
def grams(s):
    return {s[i:i+20] for i in range(len(s)-19)}
checks={g:d['id'] for d in dev for g in grams(norm(d['prefix']+d['gold']))}
bad=set()
for path in base.glob('prose-*/DEV.json'):
    for row in read(path):
        if isinstance(row,dict):
            for g in grams(norm(str(row))):
                if g in checks: bad.add(checks[g])
manifest=read(parent/'PROVENANCE.json.gz')
families={norm(v['family'].split('|')[-1]) for v in manifest.values()}
for d in dev:
    if norm(d['title']) in families:bad.add(d['id'])
del manifest
schedule=read(parent/'SCHEDULE.json.gz')
ledger=list(map(json.loads,(parent/'A-LEDGER.jsonl').read_text().splitlines()))
counts=collections.defaultdict(collections.Counter)
pos=collections.Counter()
for item,a in zip(schedule,ledger,strict=True):
    assert item['lr']==a['lr']
    total=0
    for doc,start,size,t,*_ in item['rows']:
        assert t[0]==1 and len(t)<=257 and all(i>=6 for i in t[1:-1]) and (t[-1]==2 or t[-1]>=6)
        raw=b''.join(pieces[i] for i in t)
        assert len(raw)==size
        for g in grams(norm(raw.decode())):
            if g in checks:bad.add(checks[g])
        total+=len(t)-1
        pos.update(range(len(t)-2))
        counts[a['source']].update(main=len(t)-1,aux=len(t)-2,eos=int(t[-1]==2),bytes=len(raw))
    assert total==a['targets'] and max(len(row[3])-1 for row in item['rows'])==a['length']
save('AUDIT.json',dict(sources=counts,positions=pos,rejected=sorted(bad)))
dev=[d for d in dev if d['id'] not in bad]
save('DEV.json',dev)
bench=read(root/'PREFLIGHT.json')['benchmark']
cpu=round(sum(a['cpu'] for a in ledger)*len(bench)/sum(x['cpu'] for x in bench))
print(len(dev),counts,cpu)
assert len(dev)>=40
save('PLAN.json',dict(parent=subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),
    points=points,compute=cpu,arms=['A reused','B'],weight=.25,seeds=[140801,140802,148003],
    sample='terminal first 24 x 16 full vocabulary T1 seeds 149000..149383',
    greedy='216 bytes inclusive of crossing token, 160 tokens, context256, EOS; caption 96 bytes',
    review='blind SHA order; natural complete topical new sentence, linked two, allow alternatives; harmful repetition by meaning',
    sha256={str(p.relative_to(base)):common.sha(p.read_bytes()) for p in
    [parent/n for n in ['PLAN.json','SCHEDULE.json.gz','PROVENANCE.json.gz','A-LEDGER.jsonl','DEV-CANDIDATES.json.gz']]+[base/'data/tokenizer.json',*root.glob('*.py'),root/"DEV.json",root/"AUDIT.json",root/"PREFLIGHT.json"]}))
