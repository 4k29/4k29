from analysis import *
blind=read(root/'BLIND.json')
mapping={}
for path in root.glob('[AB]-*.json.gz'):
    for v in read(path)['caps']:
        mapping[key(v)]=raw(v['x']).decode(errors='replace')
for i,(uid,(topic,text,stop)) in enumerate(blind.items()):
    if uid in mapping:
        if 'cap' in sys.argv:print(i,mapping[uid]+'|'+compact(text))
    elif 'dev' in sys.argv:print(i,topic[4:10],repr(compact(text)))
