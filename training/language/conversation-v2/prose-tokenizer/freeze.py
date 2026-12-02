"""Freeze training coordinates and a tokenizer-independent evaluation split."""
from collections import Counter
import math
import re
import unicodedata
import time
from common import *
from lexical import fit

PANELS = ('prose-depth/DEV.json', 'prose-development/DEV.json', 'prose-ratio/DEV.json',
          'prose-boundary-weights/DEV.json', 'prose-sentence-signal/DEV.json',
          'prose-recovery/DEV.json', 'prose-context-fit/FREE.json')
HISTORY = ('diverse-foundation/corpus.jsonl.gz', 'foundation-absorption-study/corpus.jsonl.gz',
           'prose-budget-scale/TRAIN.json.gz', 'prose-ratio/TRAIN.json.gz')
SOURCES = {'stair','jaquad','jawikibooks','jawikivoyage','jma'}
NORMALIZE = lambda s: ''.join(unicodedata.normalize('NFKC', s).casefold().split())

def names(row):
    values = [row.get(k) for k in ('family','title','id')]
    return {NORMALIZE(x.split('|')[-1]) for x in values if isinstance(x,str) and x}

def match_keys(text, width=20):
    return (text[i:i+width] for i in range(len(text)-width+1))

def body(ids, pieces):
    return b''.join(pieces[i] for i in ids).decode()

def dev(acquired, old, corpus):
    lookup = {}
    candidates = {}
    known = set().union(*(names(r) for r in old))
    for article in acquired:
        title = article['title']
        key = NORMALIZE(title)
        if key in known:
            continue
        for paragraph in article.get('paragraphs', []):
            if re.search(r'[\n\r\[\]「」『』]', paragraph):
                continue
            sentences = paragraph.split('。')[:3]
            if len(sentences) != 3 or not 15 <= len(sentences[0]) <= 95:
                continue
            prefix, gold = sentences[0]+'。', '。'.join(sentences[1:])+'。'
            if not 35 <= len(gold) <= 130 or any(len(s)<9 for s in sentences):
                continue
            text = NORMALIZE(prefix+gold)
            candidates[key] = dict(id='ind:'+title, title=title, panel='independent', prefix=prefix, gold=gold,
                 sha=sha((prefix+gold).encode()), source_sha=article['sha'], license='CC BY-SA 4.0',
                 revision=article['revision'], url=f"https://ja.wikipedia.org/w/index.php?oldid={article['revision']}",
                 attribution=article['url']+'?action=history')
            for gram in match_keys(text):
                lookup.setdefault(gram, set()).add(key)
            break
    rejected = set()
    for row in corpus:
        rejected.update(names(row) & candidates.keys())
        if row['source'] != 'stair':
            for p in match_keys(NORMALIZE(row['text'])):
                rejected.update(lookup.get(p, ()))
    permitted = [r for key,r in candidates.items() if key not in rejected]
    save('DEV_AUDIT.json', dict(candidates=len(candidates), rejected=sorted(rejected),
         histories=['PR105 canonical TRAIN'], selection='acquisition order after title and 20 normalized char audit',
         scope='Stored original normalized exact string and usual title aliases; unknown historical or semantic duplicates remain possible.'))
    return permitted[:32]

def windows(text, eos, encode, pieces):
    def split(fragment, offset, last):
        lists = [e(fragment) for e in encode]
        limit = 256 - last
        if max(map(len, lists)) > limit:
            mid = len(fragment)//2
            candidates = [i+1 for i,c in enumerate(fragment) if c in '。！？\n' and len(fragment)//4 < i < 3*len(fragment)//4]
            cut = min(candidates, key=lambda i:abs(i-mid)) if candidates else mid
            yield from split(fragment[:cut], offset, False)
            yield from split(fragment[cut:], offset+len(fragment[:cut].encode()), last)
        else:
            assert all(body(ts,p)==fragment for ts,p in zip(lists,pieces,strict=True))
            yield [offset, len(fragment.encode()), *[[1]+ts+([2] if last else []) for ts in lists]]
    yield from split(text, 0, eos)

def rank(row, salt):
    return sha((salt+'|'+row[0]).encode())

def main(target=2_000_000):
    enc_a, pa, ha = tokenizer('A')
    old = [r for p in PANELS for r in read(BASE/p)]
    protected = set().union(*(names(r) for r in old))
    n = set(read(BASE/'modern-corpus/STAIR_DEV_FAMILIES.json')['original_TRAIN_image_ids_reserved_for_DEV'])
    textkeys = set()
    for r in old:
        try:
            text = body(r['prefix']+r['gold'],pa)
        except UnicodeError:
            continue
        if r.get('panel') != 'caption':
            textkeys.update(match_keys(NORMALIZE(text)))
    valid = []
    dedup = set()
    rejected = Counter()
    for r in source():
        t = r['text']
        raw = sha(t.encode())
        s = r['source']
        if s not in SOURCES or not t or (s != 'stair' and t.count('。')<2):
            continue
        if raw in dedup or names(r)&protected or r.get('original_image_id') in n:
            rejected['same_source_body_or_known_dev'] += 1
            continue
        if s != 'stair' and not textkeys.isdisjoint(match_keys(NORMALIZE(t))):
            rejected['known_dev_overlap'] += 1
            continue
        valid.append((r['id'],s,r['family'],t,bool(r['tokens'] and r['tokens'][-1]==2),
                      raw))
        dedup.add(raw)
    fit_pools = tuple(sorted((r for r in valid if (r[1]=='stair')==caption), key=lambda r:rank(r,'proto-139-fit'))
                      for caption in (False,True))
    fitted = []
    for pool in fit_pools:
        count=0
        for row in pool:
            if count >= 300_000:
                break
            fitted.append(row)
            count += len(row[3])
    save('VOCAB_INDEX.json',[dict(id=r[0],source=r[1],family=r[2],sha=r[5],bytes=len(r[3].encode())) for r in fitted])
    save('TOKENIZER-B.json',fit(r[3] for r in fitted))
    enc_b, pb, hb = tokenizer('B')

    # Batch identical rows by the larger of the two encoded lengths and
    # balance updates using actual raw bytes independently of tokenization.
    pools = [iter(sorted((r for r in valid if (r[1]=='stair')==caption),key=lambda r:rank(r,'proto-139-train')))
             for caption in (False,True)]
    schedule, metadata = [], {}
    queues = [{},{}]
    mix=[0,0]
    cumulative = targets = 0
    while targets < target:
        group = min(range(2),key=mix.__getitem__)
        while True:
            entry = next(pools[group], None)
            if entry is None:
                break
            rid, s, fam, text, eos, digest = entry
            rows = list(windows(text,eos,(enc_a,enc_b),(pa,pb)))
            width=max(max(len(r[2]),len(r[3]))-1 for r in rows)
            queue=queues[group].setdefault((width-1)//24,[])
            queue.append((rid,s,fam,digest,rows,text))
            if sum(len(p[2])-1 for item in queue for p in item[4]) >= 1024:
                break
        if entry is None:
            break
        batch=[]
        for rid,s,fam,digest,rows,text in queue:
            metadata[rid]=dict(source=s,family=fam,sha=digest,text=text)
            batch.extend([rid,*r] for r in rows)
        queue.clear()
        size=sum(r[2] for r in batch)
        targets+=sum(len(r[3])-1 for r in batch)
        mix[group]+=size
        cumulative+=size
        schedule.append(dict(rows=batch,bytes=size,cumulative=cumulative))
    print('Candidate pool, aligned budget:', len(valid), targets, mix, len(schedule), flush=True)
    assert len(schedule) >= 100
    points=[]
    for portion in (.25,.5,.75,1):
        points.append(next(i for i,x in enumerate(schedule,1) if x['cumulative']>=cumulative*portion))
    warm = schedule[min(127,len(schedule)//8)-1]['cumulative']
    for item in schedule:
        pos=item['cumulative']
        item['lr']=2e-4*pos/warm if pos<=warm else 3e-5+.000085*(1+math.cos(math.pi*(pos-warm)/(cumulative-warm)))
    save('SCHEDULE.json.gz',schedule)
    save('TRAIN.json.gz',metadata)
    independent=dev(read(ROOT/'ACQUIRED.json'),old,source())
    regular=[]
    for r in read(BASE/'prose-depth/DEV.json'):
        if r['panel'] not in {'fixed','extra','caption'}:
            continue
        try:
            a,b = body(r['prefix'],pa),body(r['gold'],pa)
        except UnicodeDecodeError:
            # Caption byte fragment is recovered for exact re-encoding.
            a,b = tuple(b''.join(pa[t] for t in r[k]).hex() for k in ('prefix','gold'))
            regular.append(dict(id=r['id'],panel=r['panel'],prefix_hex=a,gold_hex=b))
        else:
            regular.append(dict(id=r['id'],panel=r['panel'],prefix=a,gold=b))
    boundary=read(BASE/'modern-corpus/next-foundation/WORD_BOUNDARY_DIAGNOSIS_PLAN.json')['cases']
    save('DEV.json',regular+independent)
    save('DATA_AUDIT.json',dict(original_sha=sha(CORPUS.read_bytes()), protected_exclusions=rejected,raw_mix=mix,
      common_bytes=cumulative,documents=len(metadata), independent=len(independent),legacy_boundary_cases=len(boundary),
      reference_rights='PR105 approved canonical corpus and provenance; frozen Wikipedia revisions separate from TRAIN'))
    save('BUDGET.json',dict(target=target,A_teachers=targets,B_teachers=sum(len(r[4])-1 for b in schedule for r in b['rows']),
                            bytes=cumulative,points=[0]+points,updates=len(schedule),tokenizers=[ha,hb]))
    print(len(schedule),targets, cumulative,mix,len(independent))

if __name__=='__main__':
    main(int(sys.argv[1]) if len(sys.argv)>1 else 2_000_000)
