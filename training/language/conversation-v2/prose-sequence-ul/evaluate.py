from decode import *
from blind import panel
from select_neg import find
import statistics as st
def score(m,x,y,seq=None):
    h=x+(y if seq is None else seq)[:len(y)-1]
    return F.cross_entropy(m(torch.tensor([h]))[0,len(x)-1:],torch.tensor(y),reduction='none').tolist()
def bp(rows,key):
    return sum(sum(v[key]) for v in rows)/sum(len(raw(v['y'])) for v in rows)/math.log(2)
def distribution(m,neg):
    content=[i for i,b in enumerate(pieces) if re.search('[ぁ-んァ-ン一-龥]',b.decode(errors='ignore'))]
    result=[]
    for j in range(0,len(neg),16):
        part=neg[j:j+16]
        z,t,*_=negative(m,part)
        probs=z.softmax(-1)
        top=probs.topk(10)
        a=0
        for v in part:
            for k in v['idx']:
                p=probs[a];c=int(t[a]);h=v['out']['tokens'][:k]
                others={h[-d] for d in range(1,min(12,k//2)+1) if h[-d:]==h[-2*d:-d]}-{c}
                result.append(dict(j=j+part.index(v),pos=k,c=c,p=float(p[c]),others=float(p[list(others)].sum()),eos=float(p[2]),lf=float(p[16]),space=float(p[38]),digits=float(p[54:64].sum()),content=float(p[content].sum()),entropy=float(-p@z[a].log_softmax(0)),top=top.indices[a].tolist(),values=top.values[a].tolist()))
                a+=1
    return result
def recovery(m,rows,original):
    histories=[[],[16],[16]*2,[16]*4,[16]*8,[16]*16,[38]*8,[55,56]*5,r.encode_raw(enc,'そして'.encode())*5]
    prompts=[];meta=[]
    for row,old in zip(rows[:12],original):
        t=old['out']['tokens']; found=find(t)
        for j,h in enumerate(histories+([t[:found[0]+4*found[1]]] if found else [])):
            prompts.append(row['x']+h)
            meta.append((row['id'],j,h,found[1] if j==9 else [0,1,1,1,1,1,1,2,len(histories[-1])][j]))
    results=[]
    for (uid,j,h,d),out in zip(meta,many(m,prompts)):
        seq=out['tokens']
        exitpos=next((i for i,t in enumerate(seq) if not d or t!=h[-d+i%d]),len(seq))
        results.append(dict(id=uid,condition=j,h=h,out=out,exit=exitpos,repeat=find(seq[exitpos:])))
    return results
@torch.inference_mode()
def evaluate(m,arm,k,neg):
    m.eval()
    dev=read(root/'DEV.json')
    rows=[]
    for v in dev:
        x,y,_=r.boundary(enc,v['prefix'].encode(),v['gold'].encode())
        rows.append(dict(id=v['id'],x=x,y=y))
    old=read(mtp/'A-5476.json.gz')['rows']
    caps=[v for v in old if v['panel']=='caption']
    regression=[v for v in old if v['panel']!='caption']
    for group,limit in [(rows,216),(caps,96)]:
        for v,out in zip(group,many(m,[v['x'] for v in group],limit)):
            v['gold']=score(m,v['x'],v['y'])
            v['out']=out
    for v in rows:
        w=min((w for w in rows if w!=v),key=lambda w:abs(len(w['x'])-len(v['x'])))
        v.update(other=w['id'],wrong=score(m,w['x'],v['y']))
    for v in regression:v['gold']=score(m,v['x'],v['y'])
    cross=[]
    for pair in read(base/'prose-context-fit/CROSSED.json'):
        a,b=pair['left'],pair['right']
        cross.append([[sum(score(m,x,v['gold']))/len(raw(v['gold'])) for v in (a,b)] for x in (a['prefix'],b['prefix'],[1])])
    dist=distribution(m,neg)
    train=many(m,[v['x'] for v in neg[:32]],cap=48)
    save(f'{arm}-{k}.json.gz',dict(rows=rows,caps=caps,cross=cross,train=train,dist=dist,regression=[[v['id'],v['gold']] for v in regression]))
    if k==364:
        original=read(root/'A-0.json.gz')['rows']
        save(f'recovery-{arm}.json.gz',recovery(m,rows,original))
        for i,row in enumerate(rows[:24]):
            save(f'samples/{arm}-{i}.json.gz',many(m,[row['x']]*16,seeds=[1500000+i*16+j for j in range(16)]))
    return rows
@torch.inference_mode()
def history(models,groups):
    data=[]
    for a,b in zip(*groups):
        x,y=a['x'],a['y']
        seqs=[y,a['out']['tokens'],b['out']['tokens']]
        n=min(map(len,seqs))
        data.append(dict(n=n,bytes=len(raw(y[:n])),excluded=len(y)-n,losses=[[score(m,x,y[:n],seq) for seq in seqs] for m in models]))
    return data
if __name__=='__main__':
    begin=timed()
    neg=read(root/'NEG.json.gz')
    for k in map(int,read(root/'POINTS.json')):
        models=[];groups=[]
        for arm in ('AB' if k else 'A'):
            print(k,arm,flush=True)
            m,_=restore(arm,k)
            save(f'grad-{arm}-{k}.json',grad(m,read(root/'CE.json.gz')[0],neg[0]))
            models.append(m.eval())
            groups.append(evaluate(m,arm,k,neg))
        save(f'history-{k}.json.gz',history(models if k else models*2,groups if k else groups*2))
    panel(root,'current')
    save('EVAL_TIME.json',[begin,timed()])
