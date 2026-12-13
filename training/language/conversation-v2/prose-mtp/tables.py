from summary import *
from collections import Counter, defaultdict
results=read(root/'RESULTS.json')
review=read(root/'REVIEW.json')
table=['# 本文と計算予算','',
       '|系列|更新|教師|CPU秒|固定BPB|独立BPB|正解履歴|自己履歴|補助BPB|caption|有害反復|',
       '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for d in results:
    history=d.get('hist',[None]*3)
    vals=[d['arm'],d['k'],d['teachers'],d['cpu'],d['fixed'],d['ind'],history[0],
          history[1 if d['arm']=='A' else 2],d.get('aux_bpb'),d['caption'],d['tag_r']]
    table.append('|'+ '|'.join('—' if v is None else f'{v:.5f}' if isinstance(v,float) else str(v) for v in vals)+'|')
(root/'TABLES.md').write_text('\n'.join(table)+'\n')
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="340"><rect width="100%" height="100%" fill="white"/>']
for offset,unit,scale in [(65,'teachers',6001409),(510,'cpu',11518)]:
    for n in (2,3,4):
        y=280-(n-1.8)*105
        svg.append(f'<path d="M{offset} {y}h340" stroke="#ccc"/><text x="{offset-24}" y="{y}">{n}</text>')
    for arm,color in [('A','#1563b4'),('B','#ba5213')]:
        pts=sorted((offset+340*v[unit]/scale,280-(v['ind']-1.8)*105) for v in results if v['arm']==arm)
        line=' '.join(f'{x},{y}' for x,y in pts)
        svg.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2"/>')
        for x,y in pts:svg.append(f'<circle cx="{x}" cy="{y}" r="3" fill="{color}"/>')
    svg.append(f'<text x="{offset}" y="310">0</text><text x="{offset+120}" y="310">{unit}</text><text x="{offset+285}" y="310">{scale}</text>')
svg.append('<text x="50" y="24">Independent BPB</text><text x="250" y="24" fill="#1563b4">A NTP</text><text x="360" y="24" fill="#ba5213">B MTP</text></svg>')
(root/'CURVE.svg').write_text(''.join(svg))
def describe(out):
    text=out['text']
    repeat=re.search(r'(.{1,25}?)\1{2,}',text,re.S)
    return dict(first_run_byte=len(text[:repeat.start()].encode()) if repeat else None,
                unit=repeat[1] if repeat else None,empty_or_space=not text.strip(),
                invalid='�' in text,digits=len(re.findall('[0-9]',text)))
detail={}
for arm in 'AB':
    panel=read(root/f'{arm}-5476.json.gz')['rows'][:44]
    detail[arm]=[]
    for i,row in enumerate(panel):
        entry=describe(row['out'])
        entry['id']=row['id']
        entry['first_difference']=next((j for j,(a,b) in enumerate(zip(row['y'],row['out']['tokens'])) if a!=b),None)
        if i<24:
            outputs=read(root/f'samples/{arm}-{i}.json.gz')
            assert len(outputs)==16
            entry['sample']=[dict(**describe(v),review=review[key(row,v)]) for v in outputs]
            entry['unique']=len(set(v['hex'] for v in outputs))
        detail[arm].append(entry)
    print(arm,sum(v['unique'] for v in detail[arm][:24]),sum(j['invalid'] for v in detail[arm][:24] for j in v['sample']))
save('DETAIL.json',detail)
