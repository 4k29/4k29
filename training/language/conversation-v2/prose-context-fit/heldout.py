"""Independence checks against known training archives and previous evaluations."""
from materials import *

def main():
    acquired=load(ROOT/'ACQUIRED.json')
    blocked=[]
    for f in ['prose-ratio/DEV.json','prose-boundary-weights/DEV.json','prose-sentence-signal/DEV.json','prose-recovery/DEV.json']:
        blocked.extend(load(BASE/f))
    for f in ('DEV.json','DEV_PART2.json'):
        blocked.extend(load(BASE/'prose-teacher-distribution'/f)['cases'])
    labels,grams=helpers['labels'],helpers['grams']
    names=set().union(*(labels(row) for row in blocked))
    badgrams=set().union(*(set(grams(row.get('prefix',row.get('full',[]))+row['gold'])) for row in blocked))
    candidates={}
    for d in acquired:
        title=d['title']
        if helpers['norm'](title) in names:continue
        picks=[]
        for body in d.get('paragraphs',[]):
            if re.search(r'\[要出典\]|\n|\r',body):continue
            sentences=[x+'。' for x in body.split('。')[:-1]]
            if len(sentences)<3:continue
            provenance=dict(license='CC BY-SA 4.0',url=f"https://ja.wikipedia.org/w/index.php?oldid={d['revision']}",
                revision=d['revision'],html_sha=d['sha'],attribution=d['url']+'?action=history')
            r=source_row(body,title,'fit:'+title,title,'wikipedia',provenance,False)
            if not r:continue
            gold=encode(''.join(sentences[1:3]))
            full=r['prefix'][1:]+gold
            if len(full)>=254 or r['gold']!=gold[:len(r['gold'])] or encode(''.join(sentences[:3]))!=full:continue
            if not set(grams(full)).isdisjoint(badgrams):continue
            r['free']=dict(prefix=r['prefix'],gold=gold,panel='context-fit-holdout',id=r['key'],budget=96,
                           text=''.join(sentences[:3]),title=title,provenance=provenance,
                           sha=hashlib.sha256(''.join(sentences[:3]).encode()).hexdigest())
            picks.append(r)
        if picks:candidates[title]=picks
    names={helpers['norm'](title):title for title in candidates}
    ix={}
    for title,cases in candidates.items():
        for case in cases:
            for g in grams(case['prefix']+case['free']['gold']):ix.setdefault(g,set()).add(title)
    rejected={}
    archives={}
    for path in [helpers['CORPUS']]+[BASE/s for s in helpers['HIST']]:
        raw=helpers['blob'](path)
        name=str(path.relative_to(BASE))
        archives[name]=hashlib.sha256(raw).hexdigest()
        for row in helpers['items'](path,raw):
            hits={names[v] for v in labels(row)&names.keys()}
            for g in grams(row.get('tokens') or row['prefix']+row['gold']):hits.update(ix.get(g,()))
            for t in hits:rejected.setdefault(t,set()).add(name)
    final={t:v for t,v in candidates.items() if t not in rejected}
    dump(ROOT/'HELDOUT_AUDIT.json',dict(archives=archives,blocked_previous=len(blocked),
         rejected={k:sorted(s) for k,s in rejected.items()},passed_articles=sorted(final)))
    dump(ROOT/'HELDOUT_POOL.json',final)
    print(len(acquired),len(candidates),len(final))

if __name__=='__main__':main()
