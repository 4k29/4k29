"""Freeze source-matched substitutions under inherited document windowing."""
import bisect
import hashlib
from collections import Counter, defaultdict
import math
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
PARENT=BASE/'prose-tokenizer'
sys.path.insert(0,str(PARENT))
from freeze import windows, NORMALIZE, match_keys
import common

PATTERNS={
    'causal':r'^(?:そのため|このため|したがって|従って|それゆえ|こうして|その結果|この結果|このことから)[、,，]',
    'conditional':r'^(?:この場合|その場合|こうした場合|このような場合)[、,，]',
    'contrast':r'^(?:しかし|一方|その一方|これに対し(?:て)?|これとは対照的に)[、,，]',
    'sequence':r'^(?:次に|その後|こうしてから|続いて)[、,，].{2,}(?:する|して|させ|入れ|付け|置[くき]|混ぜ|取り|切[るり]|加え)',
    'reference':r'^(?:これらを|これらの|これらは|この方法|この仕組み|この構造|この操作|この手順|この現象|こうした)',
    'development':r'^(?:具体的には|例えば|たとえば|すなわち)[、,，]'
}
PATTERNS={key:re.compile(value) for key,value in PATTERNS.items()}
PROSE={'jaquad','jawikibooks','jawikivoyage','jma'}

def classify(text):
    spans=[]
    start=0
    for m in re.finditer('。',text):
        sentence=text[start:m.end()]
        a,b=start,m.end()
        start=b
        if len(sentence.strip())<12 or re.search('[「」『』！？\n]',sentence):
            spans.append((a,b,None,False))
            continue
        label=next((key for key,rx in PATTERNS.items() if rx.search(sentence.lstrip())),None)
        spans.append((a,b,label,True))
    return [(a,b,kind,prev) for (prev,_,_,ok),(a,b,kind,eligible) in zip(spans,spans[1:])
            if ok and eligible and kind]

def unit(ident,text,eos,source,family,tags):
    raw=text.encode()
    return dict(id=ident,text=text,eos=eos,source=source,family=family,bytes=len(raw),
                sha=common.sha(raw),tags=tags, sentences=text.count('。'),lf=text.count('\n'),
                digits=sum(c.isdecimal() for c in text),punct=sum(text.count(c) for c in '、。！？「」'),
                script=set(re.findall('[一-龥]{2,}|[ァ-ヺ]{2,}',text)))

def main():
    old=common.read(PARENT/'TRAIN.json.gz')
    schedule=common.read(PARENT/'SCHEDULE.json.gz')
    _,p,_=common.tokenizer('A')
    eos={r[0] for batch in schedule for r in batch['rows'] if r[3][-1]==2}
    a=[unit(ident,r['text'],ident in eos,r['source'],r['family'],classify(r['text']))
       for ident,r in old.items() if r['source'] in PROSE]
    sha_a={r['sha'] for r in old.values()}
    protected=set()
    for folder in ('prose-tokenizer','prose-document-context'):
        for r in common.read(BASE/folder/'DEV.json'):
            text=r.get('prefix','')+r.get('gold','')
            protected.update(match_keys(NORMALIZE(text)))
    pool=defaultdict(list)
    counts=defaultdict(Counter)
    seen=set(sha_a)
    for row in common.source():
        source=row['source']
        if source not in PROSE:
            continue
        text=row['text']
        if text.count('。')<2:
            continue
        tags=classify(text)
        u=unit(row['id'],text,row['tokens'][-1]==2,source,row['family'],tags)
        count=counts[source]
        count.update(records=1,bytes=u['bytes'],tokens=len(row['tokens']),sentences=u['sentences'],eos=u['eos'])
        count.update(r[2] for r in tags)
        if not tags or row['id'] in old or u['sha'] in seen or not protected.isdisjoint(match_keys(NORMALIZE(text))):
            continue
        seen.add(u['sha'])
        pool[(source,u['eos'])].append(u)
    print('pool',[(k,len(v)) for k,v in pool.items()],flush=True)
    available={}
    for k,items in pool.items():
        items.sort(key=lambda u:(u['bytes'],u['id']))
        available[k]=[u['bytes'] for u in items]
    selected={}
    used=set()
    balance=Counter()
    for row in sorted(a,key=lambda u:(-u['bytes'],u['id'])):
        if row['tags']:
            continue
        k=(row['source'],row['eos'])
        if k not in pool:
            continue
        size=row['bytes']
        width=max(12,int(size*.025))
        index=available[k]
        candidates=pool[k][bisect.bisect_left(index,size-width):bisect.bisect_right(index,size+width)]
        candidates=[u for u in candidates if u['id'] not in used and abs(u['sentences']-row['sentences'])<=max(1,row['sentences']//4)
                     and abs(u['lf']-row['lf'])<=2 and abs(u['digits']-row['digits'])<=max(8,size//100)]
        if not candidates:
            continue
        def cost(u):
            delta=u['bytes']-size
            return (abs(balance[k]+delta)*.5 + abs(delta)*.55 + abs(u['digits']-row['digits'])*1.4
                + abs(u['sentences']-row['sentences'])*3 + 2*abs(u['punct']-row['punct'])
                - 4*min(len(u['script']&row['script']),8)
                - 22*(u['family']==row['family']),u['id'])
        u=min(candidates,key=cost)
        selected[row['id']]=u
        used.add(u['id'])
        balance[k]+=u['bytes']-size
    # Keep complete matched documents, then fill remaining source quotas via
    # a fixed hash of unmatched IDs. This reduces the common byte budget.
    budget=1_330_000
    original_source=Counter()
    retained_source=Counter()
    keep=set(selected)
    for row in a:
        original_source[row['source']]+=row['bytes']
        if row['id'] in keep:
            retained_source[row['source']]+=row['bytes']
    def hashed(row):
        return hashlib.sha256(('disc143|'+row['id']).encode()).digest()
    for row in sorted(a,key=hashed):
        source=row['source']
        if row['id'] not in keep and retained_source[source]+row['bytes']<=budget*original_source[source]/sum(original_source.values()):
            keep.add(row['id'])
            retained_source[source]+=row['bytes']
    a=[r for r in a if r['id'] in keep]
    approx_bytes=sum(retained_source.values())
    ca={}
    cap=0
    for item in schedule:
        for ident,o,n,_,_ in item['rows']:
            if old[ident]['source']=='stair' and ident not in ca and cap+n<=approx_bytes:
                ca[ident]=n
                cap+=n
    print('substitutions',len(selected),'byte deviations',dict(balance),'prose',approx_bytes,'short',cap,flush=True)
    # Verify availability in the actual inherited tokenizer-dependent split.
    ea,pa,ha=common.tokenizer('A')
    eb,pb,_=common.tokenizer('B')
    repl={}
    for ident,r in selected.items():
        rr=list(windows(r['text'],r['eos'],(ea,eb),(pa,pb)))
        repl[ident]=[[r['id'],*x] for x in rr]
    def assemble(make_b):
        queues=defaultdict(list)
        pending=defaultdict(int)
        out=[]
        seen=set()
        cumulative=0
        def emit(key):
            nonlocal cumulative
            rows=queues[key]
            size=sum(r[2] for r in rows)
            if not size:
                return
            cumulative+=size
            out.append(dict(rows=rows,bytes=size,cumulative=cumulative))
            queues[key]=[]
            pending[key]=0
        # The same A batch slots determine both arms' update composition.
        for batch in schedule:
            for r in batch['rows']:
                ident=r[0]
                caption=ident in ca
                if ident not in keep and not caption:
                    continue
                if ident in selected and ident in seen and make_b:
                    continue
                seen.add(ident)
                key=(caption,(len(r[3])-2)//24)
                ready=repl[ident] if make_b and ident in repl else [r]
                queues[key].extend(ready)
                pending[key]+=sum(len(y[3])-1 for y in ready)
                if pending[key]>=1024:
                    emit(key)
        for k in sorted(queues):
            emit(k)
        return out
    aa=assemble(False)
    # B shares A's padded-batch planning and caption order. Each replaced record
    # is assigned to its first A update, then its remaining old rows are skipped.
    b=[]
    consumed=set()
    total=0
    for item in aa:
        rows=[]
        for r in item['rows']:
            if r[0] not in repl:
                rows.append(r)
            elif r[0] not in consumed:
                rows.extend(repl[r[0]])
                consumed.add(r[0])
        assert rows
        count=sum(r[2] for r in rows)
        total+=count
        b.append(dict(rows=rows,bytes=count,cumulative=total))
    for schedule in (aa,b):
        end=schedule[-1]['cumulative']
        warm=schedule[min(127,len(schedule)//8)-1]['cumulative']
        for item in schedule:
            pos=item['cumulative']
            item['lr']=.0002*pos/warm if pos<=warm else .00003+.000085*(1+math.cos(math.pi*(pos-warm)/(end-warm)))
    common.ROOT=ROOT
    common.save('SCHEDULE-A.json.gz',aa)
    common.save('SCHEDULE-B.json.gz',b)
    for r in selected.values():
        del r['script']
    common.save('REPLACEMENTS.json.gz',selected)
    common.save('POOL.json',counts)
    def audit(data,sche):
        out=defaultdict(Counter)
        by_id={r['id']:r for r in data}
        fam=defaultdict(set)
        for r in data:
            label=r['source']
            fam[label].add(r['family'])
            out[label].update(documents=1,bytes=r['bytes'],eos=r['eos'],sentences=r['sentences'],
                              lf=r['lf'],digits=r['digits'],punct=r['punct'],flagged_bytes=r['bytes']*bool(r['tags']))
            out[label].update(t[2] for t in r['tags'])
        for batch in sche:
            for ident,o,n,tokens,_ in batch['rows']:
                r=by_id.get(ident)
                if r is None:
                    continue
                c=out[r['source']]
                c.update(targets=len(tokens)-1,flagged_targets=(len(tokens)-1)*bool(r['tags']))
                coords={i:len(r['text'][:i].encode()) for a,b,k,prev in r['tags'] for i in (a,b,prev)}
                intervals=[(coords[a],coords[b]) for a,b,k,prev in r['tags'] if o<=coords[prev] and coords[a]<o+n]
                at=o
                for token in tokens[1:]:
                    c['visible_flagged_targets']+=any(begin<=at<end for begin,end in intervals)
                    at+=len(pa[token])
        for source,n in out.items():
            n['families']=len(fam[source])
        return out
    common.save('AUDIT.json',dict(A=audit(a,aa),B=audit([selected.get(r['id'],r) for r in a],b),
                                 bytes_A=aa[-1]['cumulative'],bytes_B=total,
                                 matches=len(selected),teacher_B=sum(len(r[3])-1 for item in b for r in item['rows']),
                                 caption_identical=True))
    points=[0]+[next(i for i,x in enumerate(aa,1) if x['cumulative']>=aa[-1]['cumulative']*portion) for portion in (.25,.5,.75,1)]
    common.save('BUDGET.json',dict(points=points,updates=len(aa),tokenizers=[ha,ha],
         bytes_A=aa[-1]['cumulative'],bytes_B=total))
    print('finished',total,len(b),flush=True)

if __name__=='__main__':
    main()
