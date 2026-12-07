"""Build a fixed one-pass source-stratified schedule with byte-coordinate receipts."""
import bisect
import gzip
import json
import math
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PARENT=BASE/'prose-tokenizer'
sys.path.insert(0,str(PARENT))
from freeze import windows, NORMALIZE, match_keys
import common

SEED='long-budget-144'
WIKI_SHA='f4b59ae7c4519ec8b1c2aae6ba892f6b406e70e23685123acdc2b34bcf4c84ed'
WIKI_REV='b04c8d1ceb2f5cd4588862100d08de323dccfbaa'
SOURCES={'jaquad','jawikibooks','jawikivoyage','jma','stair'}
TARGET=6_000_000

def emit(name,obj):
    common.ROOT=ROOT
    common.save(name,obj)

def family(name):
    return NORMALIZE(name.split('|')[-1].removeprefix('ind:').replace('_',' '))

def digest(s):
    return common.sha((SEED+'|'+s).encode())

def forbidden():
    repo=common.REPO
    prefix='training/language/conversation-v2/'
    git=lambda *args:subprocess.check_output(['git','-C',str(repo),*args])
    paths=[p for p in git('ls-tree','-r','--name-only','HEAD',prefix).decode().splitlines()
           if p.endswith(('/DEV.json','/FREE.json','/CROSSED.json')) and '/prose-long-budget/' not in p]
    _,pieces,_=common.tokenizer('A')
    names=set()
    grams=set()
    def observe(r):
        if not isinstance(r,dict):
            return
        for k in ('title','family','id'):
            if isinstance(r.get(k),str):
                names.add(family(r[k]))
        raw=''
        for a,b in (('prefix','gold'),('x','y')):
            x,y=r.get(a),r.get(b)
            if isinstance(x,str) and isinstance(y,str):
                raw+=x+y
            elif isinstance(x,list) and isinstance(y,list):
                try:raw+=b''.join(pieces[i] for i in x+y).decode('utf8','ignore')
                except (IndexError,TypeError):pass
        grams.update(match_keys(NORMALIZE(raw)))
        if 'left' in r:observe(r['left']);observe(r['right'])
    for path in paths:
        rows=json.loads(git('show','HEAD:'+path))
        if isinstance(rows,list):
            for r in rows:observe(r)
    reserved=common.read(BASE/'modern-corpus/STAIR_DEV_FAMILIES.json')
    images=set(reserved['original_TRAIN_image_ids_reserved_for_DEV'])
    return names,grams,images,paths

def wiki_candidates(protected,grams,known_families):
    import pyarrow.parquet as pq
    shard=ROOT/'logs/wiki.parquet'
    assert common.sha(shard.read_bytes())==WIKI_SHA
    seq=[]
    for chunk in pq.ParquetFile(shard).iter_batches(batch_size=256,columns=['id','url','title','text']):
        for r in chunk.to_pylist():
            title=r['title']
            key=family(title)
            if key in known_families or key in protected or re.search(r'(一覧|曖昧さ回避|年表|の作品|の人物|一覧表|関連項目|エピソード)',title):
                continue
            seq.append(r)
    return sorted(seq,key=lambda r:digest(r['id']))

def useful(para):
    if not 125<=len(para)<=1800 or para.count('。')<3:
        return False
    if re.search(r'[「」『』<>\[\]〈〉]|https?://|脚注|出典|要出典|外部リンク|\(要|（要',para):
        return False
    if sum(c.isdecimal() for c in para)>len(para)*.065:
        return False
    return len(re.findall('[ぁ-ゖ]',para))>len(para)*.12

def acquire():
    names,grams,_,paths=forbidden()
    known={family(r.get('title') or r['family']) for r in common.source()
           if r['source']!='stair' and r.get('family')}
    selected=[]
    dev=[]
    seen=set()
    count=0
    for r in wiki_candidates(names,grams,known):
        title=r['title']
        fam=family(title)
        if fam in seen:continue
        text=r['text']
        rows=[]
        for i,m in enumerate(re.finditer(r'[^\r\n]+',text)):
            p=m.group().strip()
            if not useful(p) or not grams.isdisjoint(match_keys(NORMALIZE(p))):
                continue
            rows.append(dict(id=f"wiki202311:{r['id']}:{i}",source='wiki202311',title=title,
                family='wiki202311|'+title,text=p,eos=False,
                provenance=dict(article=r['url'],history=r['url']+'?action=history',
                  snapshot='2023-11-01',dataset_revision=WIKI_REV,license='CC BY-SA 3.0',
                  shard_sha256=WIKI_SHA, raw_article_sha256=common.sha(text.encode()),raw_char_span=[m.start(),m.end()])))
        if not rows:
            continue
        seen.add(fam)
        if r['id'] and int(r['id'])%11==0 and len(dev)<450:
            for u in rows:
                for a,b,c in zip((s:=u['text'].split('。')[:-1]),s[1:],s[2:]):
                    if min(map(len,(a,b,c)))>=12 and 22<=len(a)<=90 and len((b+'。'+c+'。').encode())<=216:
                        dev.append(dict(id='ind:'+title,family=title,title=title,panel='independent',prefix=a+'。',
                         gold=b+'。'+c+'。',provenance=u['provenance'],span_sha=common.sha((a+'。'+b+'。'+c+'。').encode())))
                        break
                else:continue
                break
            continue
        if count<17_000_000:
            for u in rows[:5]:
                selected.append(u)
                count+=len(u['text'].encode())
        if count>=17_000_000 and len(dev)>=450:
            break
    emit('NEW-CANDIDATES.json.gz',selected)
    emit('DEV-CANDIDATES.json.gz',dev)
    emit('ACQUISITION.json',dict(reject_panels=paths,train_candidates=len(selected),train_candidate_bytes=count,
      dev_candidates=len(dev),dataset_revision=WIKI_REV,wiki_sha=WIKI_SHA,
      rights='Wikimedia snapshot processed by Wikimedia/Wikipedia dataset; CC BY-SA 3.0 per dataset card; linked contributor history. Filtered paragraph extracts. No claim of individual author/bot attribution.'))
    print('new prose candidates, bytes, DEV candidates',len(selected),count,len(dev),flush=True)

def make_schedule():
    names,grams,images,paths=forbidden()
    with (ROOT/'DEV.json').open() as f:dev=json.load(f)
    for r in dev:
        if r['panel']=='independent':
            names.add(family(r['family']))
            grams.update(match_keys(NORMALIZE(r['prefix']+r['gold'])))
    ea,pa,h=common.tokenizer('A')
    eb,pb,_=common.tokenizer('B')
    pools=defaultdict(list)
    seen=set()
    rejected=Counter()
    avail=defaultdict(Counter)
    raw_rows=list(common.source())+common.read(ROOT/'NEW-CANDIDATES.json.gz')
    del dev
    for r in raw_rows:
        src=r['source']
        if src not in SOURCES|{'wiki202311'}:
            continue
        txt=r['text']
        n=NORMALIZE(txt)
        key=common.sha(n.encode())
        if not txt or not n or (src!='stair' and txt.count('。')<2):
            rejected[src+'-shape']+=1
            continue
        if key in seen:
            rejected[src+'-normalized-duplicate']+=1
            continue
        if r.get('original_image_id') in images or family(r['id']) in names or (src!='stair' and
            (family(r.get('title') or r['family']) in names or not grams.isdisjoint(match_keys(n)))):
            rejected[src+'-heldout']+=1
            continue
        seen.add(key)
        eos=bool(r['eos']) if 'eos' in r else bool(r.get('tokens') and r['tokens'][-1]==2)
        # Canonical caption records are short enough for an unsplit window.
        if src=='stair':
            ts=ea(txt)
            assert len(ts)<=256-eos and b''.join(pa[t] for t in ts)==txt.encode()
            rows=[[r['id'],0,len(txt.encode()),[1]+ts+([2] if eos else [])]]
        else:
            rows=[[r['id'],off,n,t] for off,n,t,_ in windows(txt,eos,(ea,eb),(pa,pb))]
        t=sum(len(y[3])-1 for y in rows)
        b=len(txt.encode())
        avail[src].update(records=1,bytes=b,targets=t,eos=eos)
        pools[src].append((digest(r['id']),r,rows,t,b))
    del raw_rows
    print('available',dict(avail),flush=True)
    # Fix 3M captions and 3M prose. Share established prose across the full
    # schedule and fill the residual with the audited extension.
    assert avail['stair']['targets']>=3_000_000
    quotas={s:min(avail[s]['targets'],int(avail[s]['targets']*.92)) for s in SOURCES-{'stair'}}
    quotas['stair']=3_000_000
    quotas['wiki202311']=TARGET-sum(quotas.values())
    assert avail['wiki202311']['targets']>=quotas['wiki202311']
    chunks={}
    provenance={}
    far=defaultdict(Counter)
    for src,quota in sorted(quotas.items()):
        queues=defaultdict(list)
        counts=Counter()
        batches=[]
        pools[src].sort(key=lambda x:x[0])
        for key,r,rows,t,b in pools[src]:
            if far[src]['targets']>=quota:
                break
            ident=r['id']
            provenance[ident]=dict(source=src,family=r['family'],text_sha=common.sha(r['text'].encode()),
              text_bytes=b, targets=t, image=r.get('original_image_id'),sentences=r['text'].count('。'),
              provenance=r.get('provenance') or r.get('provenance_ref'))
            if src=='wiki202311':
                provenance[ident]['text']=r['text']
            far[src].update(targets=t,bytes=b,records=1,eos=sum(row[3][-1]==2 for row in rows))
            bucket=(max(len(y[3])-1 for y in rows)-1)//24
            queues[bucket].extend(rows)
            counts[bucket]+=t
            if counts[bucket]>=1024:
                batches.append(queues.pop(bucket))
                counts[bucket]=0
        batches+=list(queues.values())
        chunks[src]=iter(batches)
    emit('PROVENANCE.json.gz',provenance)
    left=dict(chunks)
    done=Counter()
    out=[]
    n=0
    b=0
    while left:
        src=min(left,key=lambda key:(done[key]/far[key]['targets'],key))
        rows=next(left[src],None)
        if rows is None:
            del left[src]
            continue
        targets=sum(len(r[3])-1 for r in rows)
        size=sum(r[2] for r in rows)
        n+=targets
        b+=size
        done[src]+=targets
        out.append(dict(rows=rows,bytes=size,cumulative=b,cumulative_targets=n,source=src))
    warm=out[126]['cumulative_targets']
    for item in out:
        t=item['cumulative_targets']
        item['lr']=.0002*t/warm if t<=warm else .00003+.000085*(1+math.cos(math.pi*(t-warm)/(n-warm)))
    targets=[500_000,1_000_000,2_000_000,4_000_000]
    points=[0]+[next(i for i,x in enumerate(out,1) if x['cumulative_targets']>=t) for t in targets]+[len(out)]
    emit('SCHEDULE.json.gz',out)
    emit('BUDGET.json',dict(points=points,updates=len(out),tokenizers=[h,h],targets=n,bytes=b))
    emit('DATA_AUDIT.json',dict(available=avail,rejected=rejected,selected=far,
         target_requested=TARGET, actual=n, bytes=b, splits_checked=paths,
         dedup='Global normalized SHA, excluded exact 20-character overlap with DEV; new Wikipedia excludes canonical article titles/families. Family IDs retained.'))
    print('final',n,b,len(out),points,flush=True)

if __name__=='__main__':
    {'acquire':acquire,'schedule':make_schedule}[sys.argv[1]]()
