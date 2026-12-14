from ul import *
import unicodedata
def grams(s):
    s=''.join(unicodedata.normalize('NFKC',s).lower().split())
    return {s[i:i+20] for i in range(len(s)-19)}
dev=read(root/'DEV.json')
g=set.union(*(grams(v['prefix']+v['gold']) for v in dev))
hits=[]
path=base/'data/train.docs.jsonl'
for i,line in enumerate(path.open()):
    d=json.loads(line)
    assert d['partition']=='train'
    if g & grams(''.join(v['text'] for v in d['utterances'])):hits.append(d['id'])
save('OVERLAP.json',dict(tokenizer_docs=i+1,sha=common.sha(path.read_bytes()),matches=hits,dev=len(dev),families=len({v['family'] for v in dev}),grams=len(g)))
assert not hits
