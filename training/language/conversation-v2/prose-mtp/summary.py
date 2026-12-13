from evaluate import *
import statistics as st
import re

def key(row,out):
    return common.sha((row['id']+str(out['tokens'])).encode())[:14]

def blind():
    unique={}
    for path in sorted(root.glob('[AB]-*.json.gz')):
        for row in read(path)['rows']:
            if 'out' in row:
                out=row['out']
                unique[key(row,out)]=[row['id'],row['panel'],out['text'],out['stop']]
    for path in sorted((root/'samples').glob('*.gz')):
        row=read(root/'DEV.json')[int(path.name.split('-')[1].split('.')[0])]
        for out in read(path):
            unique[key(row,out)]=[row['id'],'sample',out['text'],out['stop']]
    save('BLIND.json',dict(sorted(unique.items())))

def bpb(rows,field='gold'):
    return sum(sum(row[field]) for row in rows)/sum(len(raw(row['y'])) for row in rows)/math.log(2)

def stats(arm,k,review):
    data=read(root/f'{arm}-{k}.json.gz')
    dev=data['rows'][:44]
    fixed=[v for v in data['rows'] if v['panel'] in ('fixed','extra')]
    caps=[v for v in data['rows'] if v['panel']=='caption']
    ledger=read(root/'LEDGER.json') if arm=='B' else list(map(json.loads,(parent/'A-LEDGER.jsonl').read_text().splitlines()))
    records=ledger[:k]
    cross=data['cross']
    ranks=[[a<b for a,b in pair] for pair in cross]
    out=dict(arm=arm,k=k,teachers=sum(v['targets'] for v in records),cpu=sum(v['cpu'] for v in records),
             seconds=sum(v['seconds'] for v in records),fixed=bpb(fixed),ind=bpb(dev),caption_bpb=bpb(caps),
             wrong=bpb(dev,'wrong'),bos=bpb(dev,'bos'),both=sum(a and not b for a,b,c in ranks),
             flip=sum(a!=b for a,b,c in ranks),agree=sum((a==c)+(b==c) for a,b,c in ranks),
             positive=st.mean((a[0]+b[1])/2 for a,b,_ in cross),
             negative=st.mean((a[1]+b[0])/2 for a,b,_ in cross),
             opening=[st.mean(t for row in dev for t in row['gold'][:n]) for n in (1,4,8)],
             eos=sum(v['out']['stop']=='EOS' for v in caps),
             lf=sum(bool(v['out']['text']) and not v['out']['text'].strip('\n') for v in dev))
    equal=[v for v in dev if len(v['x'])==len(dev[v['other']]['x'])]
    out['equal_length']=[len(equal),bpb(equal,'wrong')-bpb(equal)] if equal else []
    if k:
        out.update(clip=st.mean(v['clip'] for v in records),rss=max(v.get('rss',v.get('rss_kib')) for v in records),
                   delta=sum(v['delta'] for v in records),norm=st.mean(v['norm'] for v in records),
                   main=st.mean(v.get('L1',v.get('loss')) for v in records[-50:]))
    if arm=='B':
        out['aux_targets']=sum(v['aux'] for v in records)
        if k:out['aux_ce']=st.mean(v['L2'] for v in records[-50:])
        out['aux_bpb']=sum(sum(v['aux']['nll']) for v in dev)/sum(len(raw(v['y'][1:])) for v in dev)/math.log(2)
        for field in ['top1','top5','nll']:
            out[field]=st.mean(t for v in dev for t in v['aux'][field])
    if k in points:
        hist=read(root/f'history-{k}.json.gz')
        out['common']=sum(v['n'] for v in hist)
        out['bytes']=sum(v['bytes'] for v in hist)
        out['hist']=[sum(sum(v['losses'][int(arm=='B')][j]) for v in hist)/out['bytes']/math.log(2) for j in range(3)]
    if review:
        def tags(v):
            return review[key(v,v['out'])]
        good={v['id'] for v in caps if 'c' in tags(v)}
        old17={i for i,v in read(base/'prose-depth/REVIEW.json')['A-985'].items() if v['caption']}
        old21={v['id'] for v in read(base/'family-diversity/JUDGMENTS.json')['C-0'] if v['caption']}
        original=set(read(parent/'RESULTS.json')['points']['5476']['regression']['caption']['natural_caption'])
        out.update(caption=len(good),overlaps=[len(good&s) for s in [old17,old21,original]],
                   lost=sorted(original-good),new=sorted(good-original),success=sorted(good))
        for tag in 'strkn':
            out['tag_'+tag]=sum(tag in tags(v) for v in dev)
    return out

if __name__=='__main__':
    blind()
    review=read(root/'REVIEW.json') if (root/'REVIEW.json').exists() else {}
    results=[stats(arm,k,review) for k in points for arm in 'AB']+[stats('B',3005,review)]
    save('RESULTS.json',results)
