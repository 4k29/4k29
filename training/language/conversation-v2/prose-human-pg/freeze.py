from policy import *
from pilot import ids
import os, subprocess
p=base/'prose-long-budget'
tree=read(parent/'ANCESTRY.json')
for n,h in enumerate(['45e220ee231b954c7b5ed9749f675e62944472ec','75544cc0e5ae1059c55f73dece1a435db2b53ee9','6759d6979b7e7ffcb7a894c6e70a0648d70b7cd7','83dd7709d323bf7751be5a0ea30eb675e497cd64'],150):
    tree.append(dict(number=n,head=h))
for row in tree:
    row['ancestor']=subprocess.run(['git','merge-base','--is-ancestor',row['head'],tree[-1]['head']]).returncode==0
    assert row['ancestor']==(row['number'] not in (150,151,152))
save('ANCESTRY.json',tree)
train=read(parent/'TRAIN.json.gz')
cal={j for v in read(root/'CALIBRATION.json') for j in v['src']}
used=cal.union(ids)
assert not cal.intersection(ids)
assert len({train[i]['family'] for i in used})==len(used)
meta=read(p/'PROVENANCE.json.gz')
schedule=read(p/'SCHEDULE.json.gz')
sources={}
for i in sorted(used):
    j,l=train[i]['coord']
    doc,offset,size,t,*_=schedule[j]['rows'][l]
    assert t==train[i]['x']+train[i]['y']
    sources[i]=dict(doc=doc,offset=offset,size=size,info=meta[doc])
save('SOURCES.json',sources)
blocked={train[i]['family'] for i in used}
ce=read(parent/'CE.json.gz')
selected=[];left=[20000]*2
for b in ce:
    side=b['short']
    for i,v in enumerate(b['rows']):
        if meta[v[0]]['family'] in blocked or not left[side]:continue
        t=v[3][:left[side]+1]
        while len(t)>1 and '�' in raw(t).decode(errors='replace')[-1:]:t=t[:-1]
        if len(t)<2:continue
        selected.append([side,*v[-2:],t])
        left[side]-=len(t)-1
assert not any(left)
save('CE-PROPOSAL.json.gz',selected)
files=[parent/'artifacts/A-364/checkpoint.json',parent/'PLAN.json',parent/'TRAIN.json.gz',parent/'CE.json.gz',p/'SCHEDULE.json.gz',p/'PROVENANCE.json.gz',p/'DEV-CANDIDATES.json.gz',base/'data/tokenizer.json',base/'data/train.docs.jsonl',base.parent/'model.py',base/'prose-tokenizer/run.py',base/'prose-depth/train.py',base/'prose-tokenizer/common.py',base/'new_tokenizer.py',*sorted(root.glob('*.py')),root/'rating.html',root/'DEV.json',root/'CE-PROPOSAL.json.gz',root/'CALIBRATION.json',root/'PILOT.json.gz',root/'SOURCES.json',root/'PREVIOUS.json',root/'RULES.md',root/'pilot.key.json',root/'calibration.key.json',root/'pilot.html',root/'calibration.html']
save('PLAN.json',dict(parent=tree[-1]['head'],checkpoint='A-364',policy=read(root/'PILOT.json.gz')[0]['policy'],tokenizer=sha,seed=154000,groups=ids,K=8,temperature=1,limits=[216,160,256],role='pilot only; never consume as update',reviewers=[],retained_updates=0,stage='awaiting calibration',sha={os.path.relpath(f,base):common.sha(f.read_bytes()) for f in files}))
