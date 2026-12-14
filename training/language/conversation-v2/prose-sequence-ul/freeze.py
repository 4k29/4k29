import os
from ul import *
from collections import Counter
def freeze():
    cand=read(root/'CANDIDATES.json.gz')
    rules=read(root/'UNITS.json')
    neg=[]
    for v in cand:
        if v['idx'] and v['unit'] in rules:
            v['review']=rules[v['unit']]
            neg.append(v)
    random.Random(150).shuffle(neg)
    save('NEG.json.gz',neg)
    counts=Counter(v['review'] for v in neg)
    items=read(root/'CE.json.gz')
    place=[[] for b in items]
    for j in range(len(neg)):place[int((j+.5)*len(items)/len(neg))].append(j)
    m,o=restore()
    g=grad(m,items[0],neg[0])
    print(len(neg),counts,sum(len(v['idx']) for v in neg),g)
    assert g['weighted']<g['main']
    ancestry=read(mtp/'ANCESTRY.json')+[dict(number=149,head='d60977b0c1743ab9471987a44c276fd3f866d997')]
    for v in ancestry:subprocess.run(['git','merge-base','--is-ancestor',v['head'],'HEAD'],check=True)
    save('ANCESTRY.json',ancestry)
    files=[*sorted(root.glob('*.py')),root/'OVERLAP.json',root/'NEG.json.gz',root/'CE.json.gz',root/'POINTS.json',root/'DEV.json',root/'TRAIN.json.gz',root/'UNITS.json',root/'CANDIDATES.json.gz',parent/'PLAN.json',parent/'SCHEDULE.json.gz',parent/'PROVENANCE.json.gz',parent/'artifacts/A-5476/checkpoint.json',mtp/'A-5476.json.gz',mtp/'DEV.json',*sorted((mtp/'samples').glob('*.gz')),base/'data/tokenizer.json',base/'prose-context-fit/CROSSED.json',base.parent/'model.py',base/'prose-depth/train.py',base/'prose-tokenizer/run.py']
    save('PLAN.json',dict(parent=ancestry[-1]['head'],sha={os.path.relpath(f,base):common.sha(f.read_bytes()) for f in files},placement=place,counts=counts,pre=g,lr=3e-5,weight=.1,dropout='CE only',UL='one exposure per selected coordinate, one trajectory per TRAIN family',sampling='T1 all 24x16 each seed 1500000+16*i+j. Blind review one random j per i using Random(150000+i), same index for both arms and #149. All raw saved.',generation='greedy 216 bytes incl last, 160 tokens, context256 EOS; caption 96 bytes',success='natural new complete topical sentence / two linked, allow non-reference; harmful repetition by semantic breakdown; early EOS separate',recovery='first 12, LF1 2 4 8 16, space8, 12x5, そして x5, initial real cycle if present',checkpoints=read(root/'POINTS.json')))
if __name__=='__main__':freeze()
