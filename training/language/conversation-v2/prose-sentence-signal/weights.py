"""Archive matched sparse weights over canonical document byte coordinates."""
import bisect
import collections
import gzip
import hashlib
import json
import random
import re
import unicodedata
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
OLD=BASE/'prose-ratio'
PARENT=BASE/'prose-boundary-weights'
CORPUS=BASE/'modern-corpus/next-foundation/corpus.jsonl.gz'
DELTA=5/32

def load(path):
    data=path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data)

def save(path,obj):
    temp=path.with_suffix(path.suffix+'.tmp')
    text=(json.dumps(obj,ensure_ascii=False,sort_keys=True)+'\n').encode()
    temp.write_bytes(gzip.compress(text,mtime=0) if path.suffix=='.gz' else text)
    temp.replace(path)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

PIECES=list(map(bytes.fromhex,load(BASE/'data/tokenizer.json')['bytes']))
assert PIECES[0]==PIECES[2]==b'' and PIECES[16]==b'\n' and PIECES[38]==b' '
BOUND=re.compile(r'[。！？][ \t\u3000]*(?=[^\s。！？])')
QUOTES=re.compile(r'[「」『』（）()【】《》〈〉“”‘’]')

def canonical(text,ids):
    """Return lexical flags, starts, and their preceding sentence boundary token."""
    byte=[0]
    blocked=[0]
    for char in text:
        n=len(char.encode())
        byte.append(byte[-1]+n)
        for _ in range(n):
            blocked.append(blocked[-1]+(unicodedata.category(char)[0] not in 'LMN'))
    offsets=[0]
    for t in ids:offsets.append(offsets[-1]+len(PIECES[t]))
    assert offsets[-1]==byte[-1] and b''.join(PIECES[t] for t in ids)==text.encode()
    lexical=[t>=6 and a<b and blocked[b]==blocked[a] for t,a,b in zip(ids,offsets,offsets[1:])]
    heads=set()
    next_head={}
    uncertain=set()
    boundary_start=collections.Counter()
    def eligible(begin,end):
        i=bisect.bisect_left(offsets,begin)
        while i<len(ids) and offsets[i+1]<=end:
            if lexical[i]:yield i
            i+=1
    for paragraph in re.finditer(r'[^\n\r]+',text):
        start,end=paragraph.span()
        paragraph_text=paragraph.group()
        if QUOTES.search(paragraph_text):
            uncertain.update(eligible(byte[start],byte[end]))
            boundary_start['quote_paragraphs']+=1
            continue
        breaks=list(BOUND.finditer(paragraph_text))
        start_chars=[start]+[start+m.end() for m in breaks]
        sentence_ends=[start+m.start() for m in breaks]+[end]
        for j,(a,b) in enumerate(zip(start_chars,sentence_ends,strict=True)):
            positions=list(eligible(byte[a],byte[b]))[:8]
            heads.update(positions)
            if j:
                preceding=bisect.bisect_right(offsets,byte[start+breaks[j-1].start()])-1
                if positions and offsets[positions[0]]!=byte[a]:continue
                next_head.update((i,preceding) for i in positions)
                boundary_start['clear_next_sentences']+=bool(positions)
    return lexical,heads,next_head,uncertain,boundary_start

def prepare(store=True):
    schedule=load(OLD/'SCHEDULE.json.gz')
    wanted=collections.defaultdict(list)
    for step,batch in enumerate(schedule,986):
        for row,((key,off),seq) in enumerate(zip(batch['ids'],batch['rows'],strict=True)):
            wanted[key].append((step,row,off,seq))
    family={}
    totals=collections.Counter()
    by_source=collections.defaultdict(collections.Counter)
    choices=[]
    rng=random.Random(1362026)
    with gzip.open(CORPUS,'rt') as f:
        for line in f:
            doc=json.loads(line)
            key=doc['id']
            if key not in wanted:continue
            src=doc['source']
            ids=doc['tokens']
            text=doc['text']
            windows=wanted.pop(key)
            assert b''.join(PIECES[t] for t in ids).decode()==text
            if src!='stair':
                lexical,head,following,uncertain,stats=canonical(text,ids)
                totals.update(stats)
            for step,row,off,seq in windows:
                assert ids[off:off+len(seq)]==seq
                if 2 in seq:assert seq[-1]==2 and off+len(seq)==len(ids)
                totals['windows']+=1
                if src=='stair':
                    totals['short']+=len(seq)-1
                    continue
                totals['prose']+=len(seq)-1
                inner=[]
                nexts=[]
                for col,i in enumerate(range(off+1,off+len(seq))):
                    if not lexical[i]:
                        totals['protected_label']+=1
                    elif i in uncertain:
                        totals['quote_ambiguous']+=1
                    else:
                        totals['unambiguous_body']+=1
                        if i in following and following[i]>=off:nexts.append(col)
                        if i not in head:inner.append(col)
                totals['middle']+=len(inner)
                totals['next_start_with_visible_boundary']+=len(nexts)
                totals['eligible']+=len(inner)+len(nexts)
                k=min(len(nexts),len(inner)//2)
                by_source[src].update(eligible=len(inner)+len(nexts),middle=len(inner),starts=len(nexts),capacity=k)
                rng.shuffle(inner)
                rng.shuffle(nexts)
                if k:
                    family[key]=doc['family']
                    choices.extend((step,row,inner[i],inner[i+k],nexts[i],src,key) for i in range(k))
    assert not wanted
    target=round(totals['eligible']*.01/DELTA)
    if len(choices)<target:target=len(choices)
    rng.shuffle(choices)
    chosen=sorted(choices[:target])
    weights={}
    families=collections.Counter()
    for step,row,donor,b,c,src,key in chosen:
        rec=weights.setdefault(str(step),dict(donor=[],B=[],C=[]))
        for name,j in [('donor',donor),('B',b),('C',c)]:rec[name].append([row,j])
        families[family[key]]+=1
        by_source[src]['changed_triples']+=1
    audit=dict(counts=totals,source=by_source,families=families,matched_capacity=len(choices),
        selected_triples=len(chosen),moved=DELTA*len(chosen),batches=len(weights),
        delta=DELTA,raw_sha=sha(CORPUS),schedule_sha=sha(OLD/'SCHEDULE.json.gz'),
        min_weight=1-DELTA,max_weight=1+DELTA)
    if store:
        save(ROOT/'WEIGHTS.json.gz',weights)
        save(ROOT/'AUDIT.json',audit)
    return weights,audit

if __name__=='__main__':
    _,a=prepare()
    print({k:v for k,v in a.items() if k!='families'})
