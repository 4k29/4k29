"""Freeze candidate selection before inference and freeze curricula before optimization."""
import random
from recovery import *

def corpus():
    rng=random.Random(1372026)
    parent=load(BASE/'prose-ratio/SCHEDULE.json.gz')
    index=load(BASE/'prose-development/TRAIN_INDEX.json')
    groups=[[],[]]
    for item in parent:
        for (key,off),ids in zip(item['ids'],item['rows'],strict=True):
            src=index[key]['src']
            if len(ids)>249:continue
            groups[src=='stair'].append(dict(key=key,off=off,tokens=ids,src=src,take=len(ids)-1))
    for group in groups:rng.shuffle(group)
    informative=[r for r in groups[0] if r['off']==0 and candidate_boundary(r['tokens']) is not None]
    prioritized=informative[:480]
    keys={(r['key'],r['off']) for r in prioritized}
    groups[0]=prioritized+[r for r in groups[0] if (r['key'],r['off']) not in keys]
    pools=[]
    for group in groups:
        remaining=200_000
        picked=[]
        for row in group:
            if not remaining:break
            row['take']=min(row['take'],remaining)
            remaining-=row['take']
            picked.append(row)
        assert not remaining
        pools.append(picked)
    docs={}
    wanted={r['key'] for pool in pools for r in pool}
    with gzip.open(util.CORPUS,'rt') as f:
        for line in f:
            doc=json.loads(line)
            if doc['id'] in wanted:
                docs[doc['id']]={k:doc.get(k) for k in ('family','source','title','url','license','text','tokens')}
    assert set(docs)==wanted
    seen=set()
    sites=[]
    for i,r in enumerate(pools[0]):
        doc=docs[r['key']]
        assert r['tokens']==doc['tokens'][r['off']:r['off']+len(r['tokens'])]
        if r['off']==0 and doc['family'] not in seen and (k:=candidate_boundary(r['tokens'])) is not None:
            if k<=r['take']:
                sites.append(dict(row=i,key=r['key'],family=doc['family'],source=r['src'],boundary=k))
                seen.add(doc['family'])
    save(ROOT/'POOLS.json.gz',pools)
    save(ROOT/'SITES.json',sites)
    save(ROOT/'SOURCES.json.gz',{k:{a:b for a,b in v.items() if a!='tokens'} for k,v in docs.items()})
    print(len(sites),[len(p) for p in pools],flush=True)

def collect():
    model,_=start()
    pools=load(ROOT/'POOLS.json.gz')
    sites=load(ROOT/'SITES.json')
    rows=[]
    for s in sites:
        r=pools[0][s['row']]
        ids=r['tokens']
        k=s['boundary']
        run=probes(model,ids[:k],ids[k:k+8],9)
        extra=[]
        for t in run['generated'][:8]:
            if t not in SPACE:break
            extra.append(t)
        rows.append(dict(**s,trajectory=run,accepted=extra,
            reason='whitespace only, direct join to original next sentence' if extra else 'first token is not LF or ASCII space'))
    save(ROOT/'CANDIDATES.json.gz',rows)
    print('eligible',sum(bool(x['accepted']) for x in rows),flush=True)

def freeze():
    prose,short=load(ROOT/'POOLS.json.gz')
    seen=set()
    for r in prose+short:
        for i in range(r['off']+1,r['off']+r['take']+1):
            ref=r['key'],i
            assert ref not in seen
            seen.add(ref)
    candidates=load(ROOT/'CANDIDATES.json.gz')
    accepted=[s for s in candidates if s['accepted']]
    moved=0
    controlled=0
    distribution=collections.Counter()
    lengths=collections.Counter()
    for s in accepted:
        if moved>=30_000:break
        r=prose[s['row']]
        k=s['boundary']
        extra=s['accepted']
        r['insert']=[k,extra]
        r['origin']='greedy'
        moved+=r['take']-k+1
        distribution[s['source']]+=1
        lengths[len(extra)]+=1
    if moved<20_000:
        exemplars=list(dict.fromkeys(tuple(s['accepted']) for s in accepted))
        if not exemplars:
            exemplars=[(16,),(16,16),(16,)*4,(16,)*8]
        for s in candidates:
            if moved>=30_000:break
            r=prose[s['row']]
            if 'insert' in r:continue
            k=s['boundary']
            r['insert']=[k,list(exemplars[controlled%len(exemplars)])]
            r['origin']='controlled'
            moved+=r['take']-k+1
            controlled+=1
            distribution[s['source']]+=1
            lengths[len(r['insert'][1])]+=1
    # Consume complete rows, balancing cumulative prose and short targets.
    pointers=[0,0]
    totals=[0,0]
    result=[]
    while any(i<len(pool) for i,pool in zip(pointers,(prose,short))):
        rows=[]
        count=0
        while count<1000:
            available=[g for g,pool in enumerate((prose,short)) if pointers[g]<len(pool)]
            if not available:break
            g=min(available,key=lambda g:totals[g])
            r=(prose,short)[g][pointers[g]]
            pointers[g]+=1
            totals[g]+=r['take']
            count+=r['take']
            rows.append(r)
        result.append(dict(rows=rows,targets=count))
    assert totals==[200_000,200_000]
    save(ROOT/'SCHEDULE.json.gz',result)
    save(ROOT/'AUDIT.json',dict(sites=len(candidates),eligible=len(accepted),affected=moved,
        greedy_selected=sum(r.get('origin')=='greedy' for r in prose),controlled=controlled,
        source=distribution,lengths=lengths,targets=totals,updates=len(result)))
    print(load(ROOT/'AUDIT.json'))

if __name__=='__main__':
    {'corpus':corpus,'collect':collect,'freeze':freeze}[sys.argv[1]]()
