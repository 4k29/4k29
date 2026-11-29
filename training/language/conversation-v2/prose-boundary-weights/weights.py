"""Freeze sparse token weights with exact rational conservation."""
import collections
import gzip
import hashlib
import json
import re
import unicodedata
from fractions import Fraction
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
OLD=BASE/'prose-ratio'

def load(p):
    raw=p.read_bytes()
    return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

PIECES=list(map(bytes.fromhex, load(BASE/'data/tokenizer.json')['bytes']))
assert PIECES[0]==PIECES[2]==b'' and PIECES[16]==b'\n' and PIECES[38]==b' '
WS={i for i,p in enumerate(PIECES) if p and p.decode(errors='replace').isspace()}
SENTENCE=re.compile(r'。(?:[」』）】〉》”’])*[ \u3000]*(?=[一-龯ぁ-んァ-ヶ0-9「『（])')

def spans(ids):
    offsets=[0]
    for token in ids:offsets.append(offsets[-1]+len(PIECES[token]))
    text=b''.join(PIECES[t] for t in ids).decode('utf-8',errors='surrogateescape')
    positions=[0]
    for char in text:positions.append(positions[-1]+len(char.encode(errors='surrogateescape')))
    assert positions[-1]==offsets[-1]
    return text,positions,offsets

def compute():
    schedule=load(OLD/'SCHEDULE.json.gz')
    corpus=load(BASE/'prose-development/TRAIN_INDEX.json')
    stats=collections.defaultdict(collections.Counter)
    adjacency=collections.Counter()
    runs=collections.Counter()
    windows=[]
    blocks={}
    donors_info=[]
    total=0
    for step,b in enumerate(schedule,986):
        donors=[]
        body=[]
        after=[]
        for row,((key,origin),ids) in enumerate(zip(b['ids'],b['rows'],strict=True)):
            meta=corpus[key]
            src=meta['src']
            total+=len(ids)-1
            for i,t in enumerate(ids[1:],1):
                if t not in WS:continue
                stats[src][str(t)]+=1
                prev=ids[i-1]
                follow=ids[i+1] if i+1<len(ids) else -1
                adjacency[(src,t,prev,follow)]+=1
                if i<3 or i>=len(ids)-2:stats[src]['near_window_edge']+=1
                if origin+i<3 or origin+i>=meta['length']-2:stats[src]['near_document_edge']+=1
                if prev in WS:stats[src]['internal_whitespace']+=1
            for m in re.finditer(r'[ \t\n\r\u3000]+',b''.join(PIECES[t] for t in ids).decode(errors='replace')):
                val=m.group()
                runs[(src,str(len(val)), '+'.join(sorted(set(map(ord_name,val)))) )]+=1
            if src=='stair':continue
            for i in range(3,len(ids)-1):
                if ids[i-2:i+1]==[16]*3 and ids[i+1]!=2:
                    donors.append([row,i-1])
                    donors_info.append(dict(step=step,doc=key,offset=origin+i,family=meta['family'],source=src,
                        bytes=b''.join(PIECES[t] for t in ids[max(i-20,0):i+24]).hex()))
            windows.append((row,ids))
        if donors:
            for row,ids in windows:
                text,pos,offsets=spans(ids)
                blocked=set()
                for j,char in enumerate(text):
                    if char.isspace() or unicodedata.category(char).startswith('P') or 0xDC80<=ord(char)<=0xDCFF:
                        blocked.update(range(pos[j],pos[j+1]))
                eligible={i for i in range(1,len(ids)) if ids[i]>=6 and ids[i] not in WS and PIECES[ids[i]]
                          and blocked.isdisjoint(range(offsets[i],offsets[i+1]))}
                body.extend([row,i-1] for i in sorted(eligible))
                target=set()
                for match in SENTENCE.finditer(text):
                    start=pos[match.end()]
                    # An exact byte boundary prevents reweighting shared punctuation/body tokens.
                    if start not in offsets:continue
                    i=offsets.index(start)
                    if i not in eligible:continue
                    accepted=0
                    next_stop=re.search(r'[。！？\n]',text[match.end():])
                    stop=pos[match.end()+next_stop.start()] if next_stop else offsets[-1]
                    for j in range(i,len(ids)):
                        if offsets[j]>=stop or ids[j]==2:break
                        if j not in eligible:continue
                        if PIECES[ids[j]] in ('。'.encode(),'！'.encode(),'？'.encode()):break
                        target.add(j)
                        accepted+=1
                        if accepted==8:break
                after.extend([row,i-1] for i in sorted(target))
            reduction=Fraction(3*len(donors),4)
            if body and after and reduction/min(len(body),len(after))<=Fraction(1,4):
                blocks[str(step)]=dict(donor=donors,B=body,C=after)
        windows.clear()
    audit=dict(physical_targets=total,whitespace_ids=sorted(WS),source=stats,
        teacher_context=[[*k,n] for k,n in sorted(adjacency.items())],
        runs=[[*k,n] for k,n in sorted(runs.items())],candidate_donors=donors_info,
        donor_count=sum(len(x['donor']) for x in blocks.values()),updates=len(blocks),
        moved_weight=sum(0.75*len(x['donor']) for x in blocks.values()),
        receivers={k:sum(len(x[k]) for x in blocks.values()) for k in 'BC'},
        max_weight={k:max(1+.75*len(x['donor'])/len(x[k]) for x in blocks.values()) for k in 'BC'})
    return blocks,audit

def ord_name(c):
    return {32:'ASCII',9:'TAB',10:'LF',13:'CR',12288:'IDEOGRAPHIC'}[ord(c)]

if __name__=='__main__':
    blocks,audit=compute()
    save(ROOT/'WEIGHTS.json',blocks)
    save(ROOT/'AUDIT.json',audit)
    print({k:v for k,v in audit.items() if k in {'physical_targets','donor_count','updates','moved_weight','receivers','max_weight'}})
