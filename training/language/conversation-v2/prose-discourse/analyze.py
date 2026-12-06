"""Summarize frozen generation, direct-context interventions and ledgers."""
from collections import Counter
import json
import math
import re
import runpy
import statistics
import sys
from setup_study import ROOT, OLD, common

review=runpy.run_path(str(OLD/'assess.py'))
legacy=runpy.run_path(str(OLD/'summarize.py'))
budget=common.read(ROOT/'BUDGET.json')
points=budget['points']
end=points[-1]

def panel(arm,k,independent=False):
    suffix='-independent' if independent else ''
    path=f'EVAL-{arm}-{k}{suffix}.json.gz'
    rows=common.read(ROOT/path)
    grades=common.read(ROOT/'CASES.json')[path]
    splits={}
    for name in sorted({r['panel'] for r in rows}):
        subset=[r for r in rows if r['panel']==name]
        p=legacy['panel'](subset,grades)
        p['counts']=Counter()
        p['caption_success']=[r['id'] for r in subset if 'c' in grades[r['id']]['tags']]
        for r in subset:
            raw=bytes.fromhex(r['rawBytesHex'])
            text=r['text'] or ''
            repeat=legacy['repeat_text'](text)
            p['counts'].update(lf_only=bool(raw and not raw.strip(b'\n')),
              space_only=bool(raw and not raw.strip(b' ')),first_eos=r['tokens']==[2],
              digit_cycle=bool(re.search(r'[0-9０-９]{8,}',text) or (repeat and any(c.isdecimal() for c in repeat['unit']))),
              phrase_cycle=bool(repeat and len(repeat['unit'])>1 and re.search(r'[一-龯ぁ-んァ-ン]',repeat['unit'])))
        splits[name]=p
    return splits

def diag(rows,pieces):
    result={}
    for condition in rows[0]['scores']:
        total=sum(len(r['scores'][condition]) for r in rows)
        num=-sum(sum(r['scores'][condition]) for r in rows)
        size=sum(r['bytes'] for r in rows)
        values=[]
        for r in rows:
            for t,logp in zip(r['reference'],r['scores'][condition],strict=True):
                if re.search(r'[一-龯ァ-ン]{2,}',pieces[t].decode('utf8','ignore')):
                    values.append(logp)
        result[condition]=dict(nll=num/total,bpb=num/(math.log(2)*size),content_support=len(values),
          content_nll=-statistics.fmean(values) if values else None,
          onset={n:-sum(sum(r['scores'][condition][:n]) for r in rows)/sum(min(n,len(r['reference'])) for r in rows)
                 for n in (1,4,8)})
        matched=[r for r in rows if r['positions']['normal']==r['positions'][condition]]
        result[condition]['equal_length_n']=len(matched)
        result[condition]['equal_length_gain']=(
            sum(sum(r['scores']['normal'])-sum(r['scores'][condition]) for r in matched)
            / (math.log(2)*sum(r['bytes'] for r in matched)) if matched else None)
    return result

def history():
    scores={}
    for arm in 'AB':
        rows=common.read(ROOT/f'EVAL-{arm}-{end}-independent.json.gz')
        scores[arm]={(r['id'],p['offset']):p for r in rows for p in r['self_history'] if p['offset']>0}
    shared=scores['A'].keys()&scores['B'].keys()
    count=sum(scores['A'][p]['bytes'] for p in shared)
    assert all(scores['A'][p]['bytes']==scores['B'][p]['bytes'] for p in shared)
    return {arm:dict(cases=len(shared),bytes=count,**{
        c:-sum(sum(scores[arm][p][c+'_logp']) for p in sorted(shared))/(math.log(2)*count) if count else None
        for c in ('gold','self')}) for arm in 'AB'}

def collect():
    from setup_study import runner
    review['judgments']()
    _,pieces,_=runner.tokenizer('A')
    res={}
    dev={r['id']:r['relation'] for r in common.read(ROOT/'DEV.json') if r['panel']=='independent'}
    ref=common.read(ROOT.parent/'prose-document-context/CAPTION_REFERENCES.json')
    for arm in 'AB':
        tr=[json.loads(line) for line in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        curve={k:panel(arm,k) for k in points}
        final=panel(arm,end,True)['independent']
        diag_rows=common.read(ROOT/f'DIAG-{arm}-{end}-independent.json.gz')
        group={}
        for label in sorted(set(dev.values())):
            ids={k for k,v in dev.items() if v==label}
            scores=[v for k,v in final['references'].items() if k in ids]
            p=legacy['panel'](
                [r for r in common.read(ROOT/f'EVAL-{arm}-{end}-independent.json.gz') if r['id'] in ids],
                common.read(ROOT/'CASES.json')[f'EVAL-{arm}-{end}-independent.json.gz'])
            group[label]=dict(n=len(scores),bpb=p['bpb'],labels=p['labels'],
                context=diag([r for r in diag_rows if r['id'] in ids],pieces))
        cap=curve[end]['caption']['caption_success']
        res[arm]=dict(curve=curve,final=final,caption_ref={k:sorted(set(cap)&set(p['ids'])) for k,p in ref.items()},
             cross={k:legacy['cross'](ROOT/f'CROSS-{arm}-{k}.json.gz') for k in points},relations=group,
             new_context=diag(diag_rows,pieces),prior_context={
                 k:diag(common.read(ROOT/f'DIAG-{arm}-{k}.json.gz'),pieces) for k in (0,*points[2:])},
             resource=dict(wall=sum(x['seconds'] for x in tr),cpu=sum(x['cpu'] for x in tr),
                           peak_rss=max(x['rss_kib'] for x in tr),bytes=sum(x['byte_count'] for x in tr),
                           targets=sum(x['targets'] for x in tr),clips=sum(x['clip'] for x in tr),
                           update_l2=sum(x['delta'] for x in tr),gradient=statistics.fmean(x['norm'] for x in tr)))
    res['self_history']=history()
    common.save('RESULTS.json',res)
    table=legacy['table']
    fmt=legacy['fmt']
    keys=(
        ('独立本文BPB',lambda r:fmt(r['final']['bpb'])),
        ('自然一文',lambda r:r['final']['labels']['one']),
        ('自然二文',lambda r:r['final']['labels']['two']),
        ('有害反復',lambda r:r['final']['labels'].get('r',0)),
        ('話題維持',lambda r:r['final']['labels'].get('k',0)),
        ('自然caption',lambda r:len(r['curve'][end]['caption']['caption_success'])),
        ('旧17と重複',lambda r:len(r['caption_ref']['old17'])),
        ('旧21と重複',lambda r:len(r['caption_ref']['old21'])),
        ('交差両方向正解',lambda r:r['cross'][end]['counts']['both']),
        ('BOS順位一致',lambda r:r['cross'][end]['counts']['bos_same']),
    )
    rows=[[name,f(res['A']),f(res['B'])] for name,f in keys]
    for category in ('lf_only','space_only','digit_cycle','phrase_cycle','first_eos'):
        rows.append([category,*[res[a]['final']['counts'][category] for a in 'AB']])
    for context in ('normal','short','other','same_domain'):
        rows.append([context+' BPB',*[fmt(res[a]['new_context'][context]['bpb']) for a in 'AB']])
    out=['# 比較表',table(['指標','A','B'],rows),'## 学習曲線',
         table(['条件','更新','固定本文BPB','追加本文BPB','短文BPB','自然caption'],
               [[a,k,*[fmt(res[a]['curve'][k][p]['bpb']) for p in ('fixed','extra','caption')],
                 len(res[a]['curve'][k]['caption']['caption_success'])] for a in 'AB' for k in points]),
         '## 独立評価の関係別BPB',
         table(['関係','件数','A','B'],
               [[k,res['A']['relations'][k]['n'],*[fmt(res[a]['relations'][k]['bpb']) for a in 'AB']]
                for k in sorted(set(dev.values()))])]
    common.output('TABLES.md').write_text('\n\n'.join(out)+'\n')

if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='blind':
        review['display'](*args)
    elif cmd=='record':
        review['record'](args)
    elif cmd=='collect':
        collect()
