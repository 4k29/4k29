from evaluate import *
from collections import Counter
def typ(out):
    s=out['text'];t=out['tokens']
    if t[:1]==[2]:return 'firstEOS'
    if t[-1:]==[2] and not s.strip():return 'blankEOS'
    if '�' in s:return 'invalid'
    if not s.strip():return 'blank'
    cycle=re.search(r'(.{1,28}?)\1{2,}',s,re.S)
    if cycle:
        unit=cycle[1]
        if not unit.strip():return 'format'
        if unit.isdigit():return 'digits'
        return 'phrase'
    if out['stop']=='EOS':return 'shortEOS'
    return 'other'
def key(v):return common.sha((v['id']+str(v['out']['tokens'])).encode())[:14]
def compact(s):
    return re.sub(r'(.{1,28}?)\1{2,}',lambda m:'['+m[1]+'×'+str(len(m[0])//len(m[1]))+']',s,flags=re.S)
def summarize():
    results=[];blind={};pairs=[];paneldata={}
    for k in map(int,read(root/'POINTS.json')):
        hist=read(root/f'history-{k}.json.gz')
        for i,arm in enumerate('AB' if k else 'A'):
            d=read(root/f'{arm}-{k}.json.gz')
            rows=d['rows'];caps=d['caps'];dist=d['dist'];cross=d['cross']
            for v in rows+caps:
                blind[key(v)]=[v['id'],v['out']['text'],v['out']['stop']]
            for j,v in enumerate(rows):
                paneldata.setdefault((k,j),dict(id=v['id'],k=k))[arm]=dict(key=key(v),kind=typ(v['out']),cycle=find(v['out']['tokens']),stop=v['out']['stop'])
            rec=read(root/f'{arm}-ledger.json')[:k]
            ranks=[[a<b for a,b in pair] for pair in cross]
            n=sum(h['bytes'] for h in hist)
            avg=lambda f:st.mean(v[f] for v in dist)
            result=dict(k=k,arm=arm,bpb=bp(rows,'gold'),wrong=bp(rows,'wrong'),caption=bp(caps,'gold'),capEOS=sum(v['out']['stop']=='EOS' for v in caps),
            common=sum(h['n'] for h in hist),byte=n,hist=[sum(sum(h['losses'][i][j]) for h in hist)/n/math.log(2) for j in range(3)],
            crossBoth=sum(a and not b for a,b,c in ranks),bos=sum((a==c)+(b==c) for a,b,c in ranks),
            positive=st.mean((a[0]+b[1])/2 for a,b,_ in cross),negative=st.mean((a[1]+b[0])/2 for a,b,_ in cross),
            mass={f:avg(f) for f in ['p','others','lf','space','digits','entropy','eos','content']},
            greedy=st.mean(v['top'][0]==v['c'] for v in dist),
            ul=st.mean(-math.log1p(-v['p']) for v in dist),
            dev=Counter(typ(v['out']) for v in rows),train=Counter(map(typ,d['train'])),
            cost={f:sum(v[f] for v in rec) for f in ['inputs','passes','targets','n','cpu','wall','clip','delta']},
            mean={f:st.mean(v[f] for v in rec) for f in ['ce','norm','ul']} if k else {},rss=max([v['rss'] for v in rec] or [0]))
            results.append(result)
    save('BLIND.json',dict(sorted(blind.items())))
    save('TRANSITIONS.json',list(paneldata.values()))
    save('RESULTS.json',results)
if __name__=='__main__':summarize()
