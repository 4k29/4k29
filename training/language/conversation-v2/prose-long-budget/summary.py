"""Aggregate the frozen budget curve and a common byte support for self histories."""
import json
import math
import re
import runpy
import statistics
import sys
from collections import Counter
from study import ROOT,OLD,common,inputs

review=runpy.run_path(str(OLD/'assess.py'))
legacy=runpy.run_path(str(OLD/'summarize.py'))

def panels(k,new=False):
    name=f'EVAL-A-{k}'+('-independent' if new else '')+'.json.gz'
    rows=common.read(ROOT/name)
    grades=common.read(ROOT/'CASES.json')[name]
    result={}
    for kind in sorted({r['panel'] for r in rows}):
        rs=[r for r in rows if r['panel']==kind]
        p=legacy['panel'](rs,grades)
        p['natural_caption']=[r['id'] for r in rs if 'c' in grades[r['id']]['tags']]
        p['phenotypes']=Counter()
        for r in rs:
            text=r['text'] or ''
            raw=bytes.fromhex(r['rawBytesHex'])
            loop=legacy['repeat_text'](text)
            p['phenotypes'].update(lf_only=bool(raw) and not raw.strip(b'\n'),
                space_only=bool(raw) and not raw.strip(b' '),first_eos=r['tokens']==[2],
                digit=bool(re.search(r'[0-9０-９]{8,}',text) or (loop and any(c.isdecimal() for c in loop['unit']))),
                phrase=bool(loop and len(loop['unit'])>1 and re.search(r'[一-龯ぁ-んァ-ン]',loop['unit'])))
        result[kind]=p
    return result

def compare_history(points):
    pairs={}
    for k in points:
        rows=common.read(ROOT/f'EVAL-A-{k}-independent.json.gz')
        pairs[k]={(r['id'],s['offset']):s for r in rows for s in r['self_history'] if s['offset']>0}
    def stats(chosen,ks):
        shared=sorted(set.intersection(*(set(pairs[k]) for k in chosen)))
        by_byte=sum(pairs[chosen[0]][i]['bytes'] for i in shared)
        assert all(len({pairs[k][i]['bytes'] for k in chosen})==1 for i in shared)
        return {k:dict(cases=len(shared),bytes=by_byte,**{m:-sum(
            sum(pairs[k][i][m+'_logp']) for i in shared)/(math.log(2)*by_byte) if by_byte else None
            for m in ('gold','self')}) for k in ks}
    return dict(all=stats(points,points),main=stats([points[3],points[-1]],[points[3],points[-1]]))

def diagnostics(k):
    data=common.read(ROOT/f'DIAG-{k}.json.gz')
    result={}
    for panel in sorted({r['panel'] for r in data}):
        rs=[r for r in data if r['panel']==panel]
        d={}
        for key in ('normal','short','other'):
            vals=[r['logp'][key] for r in rs]
            length=math.log(2)*sum(r['bytes'] for r in rs)
            same=[r for r in rs if r['positions'][key]==r['positions']['normal']]
            d[key]=dict(bpb=-sum(sum(p) for p in vals)/length,
                onset={n:-sum(sum(v[:n]) for v in vals)/sum(min(n,len(v)) for v in vals) for n in (1,4,8)},
                same_count=len(same),
                same_gain=sum(sum(r['logp']['normal'])-sum(r['logp'][key]) for r in same)
                    /(math.log(2)*sum(r['bytes'] for r in same)) if same else None)
        result[panel]=d
    return result

def collect():
    budget,_=inputs()
    points=budget['points']
    review['judgments']()
    rows=[json.loads(s) for s in (ROOT/'A-LEDGER.jsonl').read_text().splitlines()]
    cap_ref=common.read(ROOT.parent/'prose-document-context/CAPTION_REFERENCES.json')
    res={}
    previous=set()
    for k in points:
        normal=panels(k)
        cap=set(normal['caption']['natural_caption'])
        subset=rows[:k]
        res[k]=dict(regression=normal,independent=panels(k,True)['independent'],
             context=diagnostics(k),cross=legacy['cross'](ROOT/f'CROSS-A-{k}.json.gz'),
             caption_ref={name:sorted(cap&set(v['ids'])) for name,v in cap_ref.items()},
             caption_new=sorted(cap-previous),caption_lost=sorted(previous-cap),
             targets=rows[k-1]['cumulative_targets'] if k else 0,
             raw_bytes=rows[k-1]['cumulative'] if k else 0,
             resource=dict(wall=sum(x['seconds'] for x in subset),cpu=sum(x['cpu'] for x in subset),
               peak_rss_kib=max((x['rss_kib'] for x in subset),default=0),
               gradient=statistics.fmean(x['norm'] for x in subset) if k else None,
               clips=sum(x['clip'] for x in subset),delta=sum(x['delta'] for x in subset),
               ce=rows[k-1]['loss'] if k else None,lr=rows[k-1]['lr'] if k else None))
        previous=cap
    hist=compare_history(points)
    common.save('RESULTS.json',dict(points=res,history=hist))
    fmt,tab=legacy['fmt'],legacy['table']
    out=['# 予算曲線',tab(['更新','累積教師','原文bytes','固定本文BPB','独立本文BPB','自然一文','自然二文','有害反復','LFのみ','数字循環','自然caption','旧17','旧21','caption BPB','交差両正解'],
          [[k,x['targets'],x['raw_bytes'],fmt(x['regression']['fixed']['bpb']),fmt(x['independent']['bpb']),
            x['independent']['labels'].get('one',0),x['independent']['labels'].get('two',0),x['independent']['labels'].get('r',0),
            x['independent']['phenotypes']['lf_only'],x['independent']['phenotypes']['digit'],len(x['regression']['caption']['natural_caption']),
            len(x['caption_ref']['old17']),len(x['caption_ref']['old21']),fmt(x['regression']['caption']['bpb']),x['cross']['counts']['both']]
            for k,x in res.items()]),
         '## 文脈介入',
         tab(['更新','正常BPB','短縮BPB','異話題BPB','先頭1 NLL','先頭4 NLL','先頭8 NLL'],
             [[k,*[fmt(x['context']['independent-context'][m]['bpb']) for m in ('normal','short','other')],
               *[fmt(x['context']['independent-context']['normal']['onset'][n]) for n in (1,4,8)]] for k,x in res.items()]),
         '## 主地点の共通自己履歴',
         tab(['更新','共通位置','参照bytes','正解BPB','自己BPB'],
             [[k,x['cases'],x['bytes'],fmt(x['gold']),fmt(x['self'])] for k,x in hist['main'].items()])]
    common.output('TABLES.md').write_text('\n\n'.join(out)+'\n')

if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='blind':
        review['display'](*args)
    elif cmd=='record':
        review['record'](args)
    elif cmd=='pending':
        print({p:len(review['pending'](p)) for p in ('legacy','independent')})
    elif cmd=='collect':
        collect()
