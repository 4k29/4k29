"""Derive depth comparisons from committed evidence."""
import math
import re
import runpy
import statistics
import sys
from collections import Counter

from study import OLD, PARENT, ROOT, common, inputs, records, saves

review=runpy.run_path(str(OLD/'assess.py'))
legacy=runpy.run_path(str(OLD/'summarize.py'))
fmt,table=legacy['fmt'],legacy['table']

def panels(path,ratings):
    rows=common.read(path)
    result={}
    for kind in sorted({r['panel'] for r in rows}):
        cases=[r for r in rows if r['panel']==kind]
        out=legacy['panel'](cases,ratings)
        phenotype=Counter()
        for r,p in zip(cases,out['positions'],strict=True):
            raw=bytes.fromhex(r['rawBytesHex'])
            loop=p['repeat']
            phenotype.update(lf_only=bool(raw) and not raw.strip(b'\n'),
                space_only=bool(raw) and not raw.strip(b' '),first_eos=r['tokens']==[2],
                digit=bool(re.search(r'[0-9０-９]{8,}',r['text'] or '') or
                    (loop and any(c.isdecimal() for c in loop['unit']))),
                phrase=bool(loop and len(loop['unit'])>1 and re.search(r'[一-龯ぁ-んァ-ン]',loop['unit'])))
        out.update(natural_caption=sorted(r['id'] for r in cases if 'c' in ratings[r['id']]['tags']),
                   phenotypes=phenotype)
        result[kind]=out
    return result

def contexts(path):
    rows=common.read(path)
    result={}
    for mode in ('normal','short','other','related'):
        scored=[r for r in rows if mode!='related' or r['related_same_group']]
        vals=[r['logp'][mode] for r in scored]
        bits=math.log(2)*sum(r['bytes'] for r in scored)
        same=[r for r in scored if r['position'][mode]==r['position']['normal']]
        result[mode]=dict(n=len(scored),bpb=-sum(sum(v) for v in vals)/bits,
            gain=sum(sum(r['logp']['normal'])-sum(r['logp'][mode]) for r in scored)/bits,
            onset={n:-sum(sum(v[:n]) for v in vals)/sum(min(n,len(v)) for v in vals) for n in (1,4,8)},
            same_count=len(same),
            same_gain=sum(sum(r['logp']['normal'])-sum(r['logp'][mode]) for r in same)/
                (math.log(2)*sum(r['bytes'] for r in same)) if same else None)
    return result

def history(ka,kb):
    d=common.read(ROOT/f'HISTORY-{ka}-{kb}.json.gz')
    a,b=d['scores']['A'],d['scores']['B']
    same=[i for i,r in enumerate(a) if len(set(r['positions'].values()))==1]
    def aggregate(ix):
        size=sum(a[i]['bytes'] for i in ix)
        return dict(positions=len(ix),bytes=size,by_model={
            arm:{mode:-sum(sum(rows[i]['logp'][mode]) for i in ix)/(math.log(2)*size) if size else None
                    for mode in ('gold','A','B')} for arm,rows in (('A',a),('B',b))})
    return dict(shared=aggregate(list(range(len(a)))),matched_positions=aggregate(same),
                exclusions=Counter(reason for r in d['excluded'] for reason in r['reasons']))

def resource(rows,n):
    cpu=sum(r['cpu'] for r in rows)
    wall=sum(r['seconds'] for r in rows)
    targets=sum(r['targets'] for r in rows)
    raw=sum(r['byte_count'] for r in rows)
    return dict(cpu=cpu,wall=wall,teachers_per_second=targets/wall if wall else None,
        bytes_per_second=raw/wall if wall else None,rss_kib=max((r['rss_kib'] for r in rows),default=0),
        clips=sum(r['clip'] for r in rows),mean_norm=statistics.fmean(r['norm'] for r in rows) if rows else None,
        update_l2=sum(r['delta'] for r in rows),targets=targets,raw_bytes=raw,
        flops_proxy=6*n*sum(r['nonpad'] for r in rows),nonpad=sum(r['nonpad'] for r in rows))

def collect():
    budget,_=inputs()
    points=budget['points']
    cases=review['judgments']()
    prev=common.read(PARENT/'CASES.json')
    refs=common.read(ROOT.parent/'prose-document-context/CAPTION_REFERENCES.json')
    refs['A144_26']=dict(ids=[name for name,r in prev['EVAL-A-5476.json.gz'].items() if 'c' in r['tags']])
    arms={}
    for arm,store,pts,n in (('A',PARENT,points,11225280),('B',ROOT,[0,*saves()],18623040)):
        ledger=records(store/f'{arm}-LEDGER.jsonl')
        arms[arm]={}
        for k in pts:
            base=f'EVAL-{arm}-{k}'
            normal=panels(store/f'{base}.json.gz',(prev if arm=='A' else cases)[f'{base}.json.gz'])
            cap=set(normal['caption']['natural_caption'])
            new=f'{base}-independent.json.gz'
            old=f'{base}'+('-regression' if arm=='B' else '')+'-independent.json.gz'
            independent=panels(ROOT/new,cases[new])['independent']
            old_file=store/old
            regression=panels(old_file,(prev if arm=='A' else cases)[old])['independent'] if old_file.exists() else None
            arms[arm][k]=dict(normal=normal,new=independent,old=regression,
               context=contexts(ROOT/f'CONTEXT-{arm}-{k}.json.gz'),
               cross=legacy['cross'](store/f'CROSS-{arm}-{k}.json.gz'),
               caption_ref={name:sorted(cap&set(value['ids'])) for name,value in refs.items()},
               resource=resource(ledger[:k],n))
    cp=common.read(ROOT/'COMPUTE.json')['point']
    histories={f'{ka}-{kb}':history(ka,kb) for ka,kb in [(k,k) for k in points]+[(points[-1],cp)]}
    common.save('RESULTS.json',dict(arms=arms,history=histories))
    rows=[]
    ctx=[]
    for arm,records_by_step in arms.items():
        for k,r in records_by_step.items():
            p=r['new']
            cap=r['normal']['caption']
            rsrc=r['resource']
            rows.append([arm,k,rsrc['targets'],fmt(r['normal']['fixed']['bpb']),fmt(p['bpb']),
                        p['labels'].get('one',0),p['labels'].get('two',0),p['labels'].get('r',0),
                        p['phenotypes']['lf_only'],p['phenotypes']['digit'],len(cap['natural_caption']),
                        fmt(cap['bpb']),r['cross']['counts']['both'],fmt(rsrc['cpu']),fmt(rsrc['wall'])])
            c=r['context']
            ctx.append([arm,k,*[fmt(c[m]['bpb']) for m in ('normal','short','other','related')],
                        c['other']['same_count'],fmt(c['other']['same_gain']),
                        *[fmt(c['normal']['onset'][i]) for i in (1,4,8)]])
    hist=[]
    for key,r in histories.items():
        for support,s in (('共通',r['shared']),('位置一致',r['matched_positions'])):
            hist.append([key,support,s['positions'],s['bytes'],
                         *[fmt(s['by_model'][m][h]) for m in ('A','B') for h in ('gold','A','B')]])
    out=['# 学習曲線と計算予算',
         table(['モデル','更新','教師','固定BPB','新規BPB','一文','二文','有害反復','LFのみ','数字循環','caption','caption BPB','交差両正解','CPU秒','wall秒'],rows),
         '## 前文の入れ替え',table(['モデル','更新','正常BPB','短縮BPB','異話題BPB','同分野の別前文BPB','同長件数','同長でのBPB差','先頭1 NLL','先頭4 NLL','先頭8 NLL'],ctx),
         '## 共通参照の交差履歴',table(['A/B更新','範囲','参照窓','参照bytes','A採点 正解','A採点 A履歴','A採点 B履歴','B採点 正解','B採点 A履歴','B採点 B履歴'],hist)]
    common.output('TABLES.md').write_text('\n\n'.join(out)+'\n')

if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='collect':
        collect()
    elif cmd=='blind':
        review['display'](*args)
    elif cmd=='record':
        review['record'](args)
    elif cmd=='pending':
        print({p:len(review['pending'](p)) for p in ('legacy','independent')})
