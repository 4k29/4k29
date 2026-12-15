import re
from policy import *
import unicodedata
def norm(s):return ''.join(unicodedata.normalize('NFKC',s).lower().split())
def grams(s):
    x=norm(s)
    return {x[i:i+20] for i in range(len(x)-19)}
p=base/'prose-long-budget'
pool=read(p/'DEV-CANDIDATES.json.gz')
known=set(); titles=set(); hashes={}
for f in sorted(base.glob('prose-*/DEV.json')):
    if f.parent==root:continue
    hashes[str(f.relative_to(base))]=common.sha(f.read_bytes())
    known.update(grams(f.read_text()))
    for v in read(f):
        if isinstance(v,dict):titles.add(norm(str(v.get('title',''))))
for v in read(p/'PROVENANCE.json.gz').values():titles.add(norm(v['family'].split('|')[-1]))
checks=set.union(*(grams(v['prefix']+v['gold']) for v in pool))
for line in (base/'data/train.docs.jsonl').open():
    d=json.loads(line)
    assert d['partition']=='train'
    known.update(checks & grams(''.join(t['text'] for t in d['utterances'])))
prev=None;buf=''
for b in read(p/'SCHEDULE.json.gz'):
    for doc,offset,_,t,*a in b['rows']:
        text=raw(t).decode()
        known.update(checks & grams((buf if doc==prev else '')+text))
        prev=doc;buf=text[-50:]
dev=[]
for i,v in enumerate(pool):
    gs=grams(v['prefix']+v['gold'])
    if norm(v['title']) in titles or gs&known or len(v['gold'].encode())>216:continue
    if not re.search('は|とは',v['prefix']) or re.match('彼|この|その|しかし|また|それ|同年',v['prefix']):continue
    titles.add(norm(v['title']));known.update(gs)
    dev.append(v)
    if len(dev)==44:break
print(len(dev))
save('DEV.json',dev)
save('PREVIOUS.json',hashes)
