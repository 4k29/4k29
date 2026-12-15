import re,json,itertools,statistics,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
fields='score partial fit subject grammar news consistent complete repeat coinage invalid'.split()
def require(ok,why):
    if not ok:raise ValueError(why)
def validate(d,key):
    require(set(d)=={'panel','id','answers'} and d['panel']==key['panel'] and re.fullmatch('R[0-9]{3}',d['id']),'panel or ID')
    require(set(d['answers'])==set(key['mapping']),'incomplete or extra')
    for v in d['answers'].values():
        require(set(v)==set(fields+['note']) and isinstance(v['note'],str) and len(v['note'])<=500,'schema')
        for f in fields:
            opts=['?']+list('01234' if f=='score' else '012' if f=='partial' else '01')
            require(v[f] in opts,'attribute')
    return d
def compare(x,y):
    n=len(x)
    obs=sum((a-b)**2 for a,b in zip(x,y))/n
    exp=sum((a-b)**2 for a in x for b in y)/(n*n)
    return dict(exact=sum(a==b for a,b in zip(x,y))/n,mae=sum(abs(a-b) for a,b in zip(x,y))/n,qwk=1-obs/exp if exp else None)
def assess(code,paths):
    key=json.loads((root/(code+'.key.json')).read_text())
    ids=list(key['mapping'])
    docs=[validate(json.loads(Path(p).read_bytes()),key) for p in paths]
    require(len({d['id'] for d in docs})==len(docs)>=2,'two distinct independent raters needed')
    require(all(d['answers'][i]['score']!='?' for d in docs for i in ids),'unresolved score')
    values=[[int(d['answers'][i]['score']) for i in ids] for d in docs]
    agreement=[compare(a,b) for a,b in itertools.combinations(values,2)]
    ok=all(v['qwk'] is not None and v['qwk']>=.4 for v in agreement)
    result=dict(agreement=agreement,passed=ok,files=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths])
    if code=='calibration':return result
    import gzip
    groups=json.loads(gzip.decompress((root/'PILOT.json.gz').read_bytes()))
    high=[];vary=set();semantic=set();agree=total=0
    for j,g in enumerate(groups):
        group=[i for i in ids if key['mapping'][i][0]==j]
        def scores(i):return [int(d['answers'][i]['score']) for d in docs]
        for i in group:
            v=g['outputs'][key['mapping'][i][1]]
            if min(scores(i))>=2 and len(v['tokens'])>=4 and bytes.fromhex(v['hex']).strip():high.append(j)
        for i,h in itertools.combinations(group,2):
            if statistics.mean(scores(i))!=statistics.mean(scores(h)):vary.add(j)
            diffs=[a-b for a,b in zip(scores(i),scores(h))]
            for a,b in itertools.combinations(diffs,2):
                if a or b:total+=1;agree+=int(a*b>0)
            if (min(diffs)>0 or max(diffs)<0) and all(d['answers'][i]['repeat']==d['answers'][h]['repeat']!='?' and any({d['answers'][i][f],d['answers'][h][f]}=={'0','1'} for f in ('fit','news','subject','consistent')) for d in docs):semantic.add(j)
    result.update(high=len(high),families=len(set(high)),vary=len(vary),semantic=len(semantic),relative=agree/max(1,total),
                  passed=ok and len(high)>=8 and len(set(high))>=4 and len(vary)>=8 and len(semantic)>=2 and total>0 and agree/total>=.6)
    return result
if __name__=='__main__':
    import sys
    print(json.dumps(assess(sys.argv[1],sys.argv[2:]),indent=2))
