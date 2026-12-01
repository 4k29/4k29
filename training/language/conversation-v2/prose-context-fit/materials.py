"""Propose pairs of intact human paragraphs; selection is separately reviewed."""
import difflib
import hashlib
import itertools
import re
import runpy
import unicodedata
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
sys.path.insert(0,str(BASE))
from new_tokenizer import Encoder
helpers=runpy.run_path(str(BASE/'prose-development/freeze.py'))
tokenizer=helpers['read'](BASE/'data/tokenizer.json')
pieces=[bytes.fromhex(x) for x in tokenizer['bytes']]
encode=Encoder(tokenizer)
dump=helpers['dump']
load=helpers['read']

def source_row(text,title,key,family,src,provenance,require_anchor):
    if re.search(r'[\n\r\[\]「」『』]',text):return None
    s=[x+'。' for x in text.split('。')[:-1]]
    if len(s)<2:return None
    if re.match(r'^(?:しかし|そこで|一方|また、|さらに|その後|これ|この|これら|それ|その|当時)',s[0]):return None
    label=re.split(r'[（(（_/]',title)[0]
    if len(label.strip())<2:return None
    if require_anchor and (label not in s[0] or label not in s[1]):return None
    x,y=encode(s[0]),encode(s[1])
    if min(len(x),len(y))<11 or max(len(x),len(y))>98 or x+y!=encode(s[0]+s[1]):return None
    if b''.join(pieces[k] for k in x+y)!=(s[0]+s[1]).encode():return None
    return dict(title=title,family=family,key=key,source=src,x=s[0],y=s[1],prefix=[1]+x,gold=y,
                source_sha=hashlib.sha256(text.encode()).hexdigest(),provenance=provenance,
                raw_hex=(s[0]+s[1]).encode().hex(),text_sha=hashlib.sha256((s[0]+s[1]).encode()).hexdigest())

def propose(rows):
    def grams(r):
        s=r['x']+r['y']
        return set(zip(s,s[1:]))
    grams_by=[grams(r) for r in rows]
    ranked=[]
    for (i,a),(j,b) in itertools.combinations(enumerate(rows),2):
        if a['source']!=b['source'] or a['family']==b['family']:continue
        if max(len(a['prefix'])/len(b['prefix']),len(b['prefix'])/len(a['prefix']),
               len(a['gold'])/len(b['gold']),len(b['gold'])/len(a['gold']))>1.8:continue
        if bool(re.search('[0-9０-９]',a['y']))!=bool(re.search('[0-9０-９]',b['y'])):continue
        common=len(grams_by[i]&grams_by[j])
        sim=common/len(grams_by[i]|grams_by[j])
        if common<7:continue
        score=sim/(1+abs(len(a['gold'])-len(b['gold']))/35)
        ranked.append((score,i,j))
    ranked.sort(reverse=True)
    counts={}
    pairs=[]
    for score,i,j in ranked:
        if max(counts.get(i,0),counts.get(j,0))>=4:continue
        counts[i]=counts.get(i,0)+1
        counts[j]=counts.get(j,0)+1
        pairs.append(dict(id=len(pairs),left=rows[i],right=rows[j],similarity=score))
    return pairs

def train():
    rows={}
    with gzip.open(helpers['CORPUS'],'rt') as stream:
        for line in stream:
            d=json.loads(line)
            if d['source'] not in ('jaquad','jawikivoyage','jawikibooks'):continue
            for seq in d['text'].splitlines():
                sentences=[x+'。' for x in seq.split('。')[:-1]]
                for at in range(min(3,len(sentences)-1)):
                    chunk=''.join(sentences[at:at+2])
                    r=source_row(chunk,d['title'],d['id'],d['family'],d['source'],
                                  {'license':'CC BY-SA 3.0' if d['source']=='jaquad' else 'CC BY-SA 4.0',
                                   'source':d.get('provenance')},False)
                    if not r:continue
                    label=re.split(r'[（(（_/]',d['title'])[0]
                    if label not in r['x']:continue
                    # Preserve actual paragraph context, never synthesize an anchoring noun.
                    bucket=rows.setdefault(r['family'],[])
                    if len(bucket)<3:bucket.append(r)
    pairs=propose([r for bucket in rows.values() for r in bucket])
    dump(ROOT/'TRAIN_PROPOSALS.json',pairs)
    print(len(rows),len(pairs))

if __name__=='__main__':train()
