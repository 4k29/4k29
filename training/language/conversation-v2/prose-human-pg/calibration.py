from policy import *
train=read(parent/'TRAIN.json.gz')
items=[]
def add(i,j,kind,count=1,tail=None):
    text=raw(train[j]['y']).decode()
    assert text.count('。')>=count
    text='。'.join(text.split('。')[:count])+'。'
    if tail:text=text[:text.index(tail)+len(tail)]
    items.append(dict(prompt=train[i]['prefix'],src=[i,j],kind=kind,hex=text.encode().hex()))
for i,n in [(156,1),(163,1),(241,2),(349,2),(160,1),(355,1)]:add(i,i,'original',n)
add(661,241,'different sensory referent')
add(494,407,'different language')
add(320,320,'fragment',tail='隔壁で仕切って')
add(409,409,'fragment',tail='運転台のみ')
add(301,301,'fragment',tail='連結された')
add(279,279,'excerpt',tail='金座は')
m,_=restore()
for i,g in [(139,False),(407,False),(320,True),(349,True)]:
    v=train[i]
    result=rollout(m,v['x'],180000+i,1,g)[0]
    items.append(dict(prompt=v['prefix'],src=[i],kind='greedy' if g else 'sample',**result))
    print(i,repr(bytes.fromhex(result['hex']).decode(errors='replace')[:46]),flush=True)
save('CALIBRATION.json',items)
