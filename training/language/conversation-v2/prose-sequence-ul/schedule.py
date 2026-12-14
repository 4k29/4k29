from ul import *
schedule=read(parent/'SCHEDULE.json.gz')
parts=[[],[]];left=[200000,200000]
for j,b in enumerate(schedule):
    rows=[]
    side=int(b['rows'][0][0].startswith('stair'))
    for i,row in enumerate(b['rows']):
        assert int(row[0].startswith('stair'))==side
        if not left[side]:break
        t=row[3][:left[side]+1]
        if len(t)<len(row[3]):
            while '�' in raw(t).decode(errors='replace')[-1:]:t=t[:-1]
        if len(t)<=1:continue
        rows.append([row[0],row[1],len(raw(t)),t,j,i])
        left[side]-=len(t)-1
    if rows:parts[side].append(dict(rows=rows,short=side,lr=3e-5))
    if not sum(left):break
print(left,list(map(len,parts)))
assert not sum(left)
a=[b for _,_,b in sorted(((i+.5)/len(p),side,b) for side,p in enumerate(parts) for i,b in enumerate(p))]
total=[0]
for b in a:total.append(total[-1]+sum(len(v[3])-1 for v in b['rows']))
pts=[min(range(len(total)),key=lambda i:abs(total[i]-k)) for k in range(0,400001,100000)]
save('CE.json.gz',a)
save('POINTS.json',dict(zip(pts,[total[i] for i in pts])))
