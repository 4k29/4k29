from ul import *
from collections import Counter
def find(t):
    for i in range(len(t)):
        for p in range(1,10):
            unit=t[i:i+p]
            if i+5*p>len(t) or t[i:i+5*p]!=unit*5:continue
            j=i+5*p
            while j<len(t) and t[j]==t[j-p]:j+=1
            return i,p,j
def collect(v):
    t=v['out']['tokens']; y=v['y']
    div=next((i for i,(a,b) in enumerate(zip(t,y)) if a!=b),min(len(t),len(y)))
    v.update(div=div,idx=[])
    match=find(t)
    if not match:return 'no five cycles'
    i,p,j=match
    unit=t[i:i+p]
    text=raw(unit).decode(errors='replace')
    v.update(begin=i,period=p,end=j,unit=text)
    if min(unit)<6 or not text:return 'special'
    if raw(unit)*3 in raw(v['x']+y):return 'reference recurrence'
    if j-i<max(10,p*5):return 'short'
    if '�' in text:return 'partial unicode'
    if re.fullmatch('[0-9]+',text) and j-i<16:return 'possible number'
    start=max(i+max(9 if text.isdigit() else 4,3*p),div+1)
    idx=[k for k in range(start,min(j,start+10)) if k>=len(y) or t[k]!=y[k]]
    if not idx:return 'no safe continuation'
    v.update(idx=idx,negative=[t[k] for k in idx],prob=[v['out']['p'][k] for k in idx])
    return 'candidate'
if __name__=='__main__':
    data=read(root/'TRAIN.json.gz')
    for v in data:v['why']=collect(v)
    print(Counter(v['why'] for v in data))
    print(Counter(v['unit'] for v in data if v['idx']))
    save('CANDIDATES.json.gz',data)
