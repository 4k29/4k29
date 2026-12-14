from ul import *
start=timed()
m,o=restore()
m.eval()
pool=read(parent/'SCHEDULE.json.gz')
meta=read(parent/'PROVENANCE.json.gz')
seen=set();rows=[];counts={}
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
    if len(rows)>=416:break
print(counts,flush=True)
for i,v in enumerate(rows):
    v['out']=gen(m,v['x'],n=48)
    if i%50==0:print(i,flush=True)
save('FIRST.json.gz',rows)
save('ACQ1.json',[start,timed(),counts])
