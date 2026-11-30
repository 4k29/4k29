"""Pin evaluation inputs, histories, and exact continuation dependencies."""
import collections
import hashlib
import json
import runpy
from recovery import ROOT,BASE,PIECES,load,save,sha
OLD=BASE/"prose-ratio"
PARENT=BASE/"prose-boundary-weights"

prior=runpy.run_path(str(BASE/'prose-development/freeze.py'))
EXCLUDE=set('影絵 塩昆布 味付け 枕カバー 足拭きマット 木彫り つるべ 収穫 乾燥 魚醤 笛吹き 簾'.split())
def evaluations():
    encoder=prior['Encoder'](load(BASE/'data/tokenizer.json'))
    already=load(OLD/'DEV.json')
    blocked=already + load(PARENT/'DEV.json') + load(BASE/'prose-teacher-distribution/DEV.json')['cases'] + load(BASE/'prose-teacher-distribution/DEV_PART2.json')['cases']
    labels=prior['labels']
    grams=prior['grams']
    forbidden=set().union(*(labels(r) for r in blocked))
    forbidden_tokens=set().union(*(set(grams(r.get('prefix',r.get('full',[]))+r['gold'])) for r in blocked))
    pool={}
    rejected={}
    idx=collections.defaultdict(set)
    norm=prior['norm']
    blocked += load(BASE/'prose-sentence-signal/DEV.json')
    forbidden.update(set().union(*(labels(r) for r in blocked)))
    forbidden_tokens.update(set().union(*(set(grams(r.get('prefix',r.get('full',[]))+r['gold'])) for r in blocked)))
    for r in load(ROOT/'DEV_SOURCES.json'):
        title=r['title']
        if title in EXCLUDE or not r.get('paragraphs'):continue
        text=r['paragraphs'][0]
        s=[x+'。' for x in text.split('。')[:-1]][:3]
        joined=''.join(s)
        p,g=encoder(s[0]),encoder(''.join(s[1:]))
        if (any(x in joined for x in ('[要出典]','\n')) or len(s)!=3 or not g or len(p)+len(g)>255
            or p+g!=encoder(joined) or encoder(s[1])+encoder(s[2])!=g or norm(title) in forbidden or not forbidden_tokens.isdisjoint(grams(p+g))):
            rejected[title]=['boundary, prior evaluation overlap, or editorial marker']
            continue
        assert b''.join(PIECES[x] for x in p+g).decode()==joined
        pool[title]=dict(id='recovery:'+title,panel='recovery-holdout',title=title,prefix=[1]+p,gold=g,budget=96,text=joined,
            family=title,second_offset=len(encoder(s[1])),revision=r['revision'],sha=hashlib.sha256(joined.encode()).hexdigest(),
            license='CC BY-SA 4.0',attribution=r['url']+'?action=history',
            url=f"https://ja.wikipedia.org/w/index.php?oldid={r['revision']}")
        for gram in grams(p+g):idx[gram].add(title)
    names={norm(k):k for k in pool}
    archives={}
    for path in [prior['CORPUS']]+[BASE/s for s in prior['HIST']]:
        raw=prior['blob'](path)
        name=str(path.relative_to(BASE))
        archives[name]=hashlib.sha256(raw).hexdigest()
        for row in prior['items'](path,raw):
            hits={names[k] for k in labels(row)&names.keys()}
            for g in grams(row.get('tokens') or row['prefix']+row['gold']):hits.update(idx.get(g,()))
            for hit in hits:
                if name not in rejected.setdefault(hit,[]):rejected[hit].append(name)
    accepted=[v for k,v in pool.items() if k not in rejected][:36]
    assert len(accepted)>=20,len(accepted)
    save(ROOT/'DEV.json',accepted)
    save(ROOT/'DEV_AUDIT.json',dict(archives=archives,rejected=rejected,accepted=[r['id'] for r in accepted]))

if __name__=="__main__":
    evaluations()
