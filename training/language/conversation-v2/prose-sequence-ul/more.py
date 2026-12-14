from decode import *
start=timed()
m,o=restore()
m.eval()
pool=read(parent/'SCHEDULE.json.gz')
meta=read(parent/'PROVENANCE.json.gz')
first=read(root/'FIRST.json.gz');seen={v['family'] for v in first};rows=[];counts={}
for j,item in enumerate(pool):
    for i,(doc,startbyte,size,t,*_) in enumerate(item['rows']):
        info=meta[doc];f=info['family'];s=info['source']
        if f in seen or counts.get(s,0)>={'stair':36,'jaquad':140,'wiki202311':180}.get(s,40):continue
        if startbyte:continue
        b=raw(t)
        end=b.find('。'.encode())+3 if s!='stair' else len(b)//2
        if end<12:continue
        cut=next((q for q in range(4,min(len(t)-4,80)) if len(raw(t[:q]))>=end and '�' not in raw(t[:q]).decode(errors='replace')),None)
        if not cut:continue
        seen.add(f);counts[s]=counts.get(s,0)+1
        rows.append(dict(family=f,source=s,coord=[j,i],x=t[:cut],y=t[cut:],prefix=raw(t[:cut]).decode()))
    if len(rows)>=352:break
for v,out in zip(rows,many(m,[v['x'] for v in rows],cap=96)):
    v['out']=out
    seq=v['x']+out['tokens']
    with torch.no_grad():
        z=m(torch.tensor([seq[:-1]]))[0,len(v['x'])-1:]
        if z.argmax(1).tolist()!=out['tokens']:
            v['out']=gen(m,v['x'],n=96);continue
        out['p']=z.softmax(1).gather(1,torch.tensor(out['tokens'])[:,None]).flatten().tolist()
save('TRAIN.json.gz',first+rows)
save('ACQ.json',[start,timed(),counts])
