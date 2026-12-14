from analysis import *
from collections import defaultdict
labels=read(root/'REVIEW.json')
reports={}
for arm in 'AB':
    d=read(root/f'{arm}-364.json.gz')
    rec=read(root/f'recovery-{arm}.json.gz')
    diag={}
    for c in range(10):
        sub=[v for v in rec if v['condition']==c]
        diag[c]=[len(sub),sum(v['exit']<len(v['out']['tokens']) for v in sub),sum(v['repeat']!=None for v in sub),sum(v['out']['stop']=='EOS' for v in sub),sum(v['exit'] for v in sub)]
    print(arm,diag)
    for folder in [root,mtp]:
        outputs=[v for i in range(24) for v in read(folder/f'samples/{arm}-{i}.json.gz')]
        stats=Counter(typ(v) for v in outputs)
        print(arm,folder.name,stats)
        reports[folder.name+arm]=dict(count=len(outputs),types=stats,unique=len({v['hex'] for v in outputs}))
    reports[arm]=dict(recovery=diag)
    old=read(mtp/'A-5476.json.gz')['rows']
    refs=[v for v in old if v['panel']!='caption']
    for k in [0,91,181,272,364]:
        data=read(root/f'{arm if k else "A"}-{k}.json.gz')
        rows=data['rows']
        reg=data['regression']
        assert all(v['id']==w[0] for v,w in zip(refs,reg,strict=True))
        for v,w in zip(refs,reg):v['gold']=w[1]
        reports[arm][k]=dict(regressionBPB=bp(refs,'gold'),greedy=[dict(id=v['id'],key=key(v),label=labels[key(v)],type=typ(v['out']),text=v['out']['text'],first_difference=next((j for j,(a,b) in enumerate(zip(v['y'],v['out']['tokens'])) if a!=b),None)) for v in rows])
save('DETAIL.json',reports)
a,b=[reports[arm][364]['greedy'] for arm in 'AB']
print(Counter((u['type'],v['type']) for u,v in zip(a,b)))
table=['# 終端の入力別移行','', '初出の3連続文字列を分類。other は厳密3連続なし。年月の変形反復なども意味審査では有害になり得る。全文はDETAIL.json。','','|入力|A|B|A冒頭|B冒頭|','|---|---|---|---|---|']
for u,v in zip(a,b):
    x,y=[compact(z['text']).replace('\n','↵').replace('|','｜')[:28] for z in [u,v]]
    table.append(f"|{u['id'][4:]}|{u['type']}|{v['type']}|{x}|{y}|")
(root/'PAIRS.md').write_text('\n'.join(table)+'\n')
