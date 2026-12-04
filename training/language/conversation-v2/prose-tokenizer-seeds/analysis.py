"""Rederive byte-aligned replay comparisons and seeded output categories."""
import json
import math
import platform
import re
import runpy
import statistics as stats
from collections import Counter
from study import ROOT, AB, C, common, runner, parent, tokenizer

review=runpy.run_path(str(AB/'assess.py'))
helpers=runpy.run_path(str(AB/'summarize.py'))
POINTS=(0,448,897,1347,1794)

def slot(arm,seed):
    return 'B' if arm=='C' and seed=='old' else arm

def folder(arm,seed):
    return parent(arm) if seed=='old' else ROOT

def file(arm,seed,k,kind='EVAL',independent=False):
    extra='-independent' if independent else ''
    return folder(arm,seed)/f'{kind}-{slot(arm,seed)}-{k}{extra}.json.gz'

def existing_reviews():
    known={}
    for p in (AB,C):
        known.update(common.read(p/'REVIEW.json'))
    known.update(review['decisions']())
    common.save('REVIEW.json',known)

def generated_class(r,label):
    raw=bytes.fromhex(r['rawBytesHex'])
    text=r['text'] or ''
    cycle=helpers['repeat_text'](r['text'])
    if not r['strictUtf8']: phenotype='invalid_utf8'
    elif not raw and r['tokens']==[2]: phenotype='first_eos'
    elif raw and not raw.strip(b'\n'): phenotype='lf_only'
    elif raw and not raw.strip(b' \t'): phenotype='space_only'
    elif not text.strip(): phenotype='blank_other'
    elif re.search(r'[0-9０-９]{8,}',text): phenotype='digit_cycle'
    elif cycle and len(cycle['unit'])>1 and re.search(r'[一-龯ぁ-んァ-ン]',cycle['unit']): phenotype='phrase_cycle'
    elif cycle or 'r' in label['tags']: phenotype='text_cycle'
    else: phenotype='other'
    return dict(kind=phenotype, bytes=len(raw),characters=len(text) if r['strictUtf8'] else None,
       repeat=cycle,stop=r['stop'],max_lf=max(map(len,re.findall('\n+',text)),default=0),
       max_space=max(map(len,re.findall(' +',text)),default=0),
       repeat_sentence=len(text.split('。')[:-1])>len(set(text.split('。')[:-1])))

def reviewed(arm,seed,k,independent=False):
    path=file(arm,seed,k,independent=independent)
    rows=common.read(path)
    labels=common.read(path.parent/'CASES.json')[path.name]
    processed={}
    for panel in sorted({r['panel'] for r in rows}):
        here=[r for r in rows if r['panel']==panel]
        p=helpers['panel'](here,labels)
        kinds={r['id']:generated_class(r,labels[r['id']]) for r in here}
        p['phenotypes']=kinds
        p['kind_counts']=dict(Counter(z['kind'] for z in kinds.values()))
        p['caption_ids']=sorted(r['id'] for r in here if 'c' in labels[r['id']]['tags'])
        processed[panel]=p
    return processed

def collect():
    review['judgments']()
    finals={}
    curves={}
    training={}
    crossed={}
    raw={}
    for arm in 'ABC':
        for seed in ('old','new'):
            key=f'{arm}-{seed}'
            curves[key]={str(k):reviewed(arm,seed,k) for k in POINTS}
            finals[key]=reviewed(arm,seed,1794,True)['independent']
            raw[key]=common.read(file(arm,seed,1794,independent=True))
            crossed[key]={str(k):helpers['cross'](file(arm,seed,k,'CROSS')) for k in POINTS}
            base=folder(arm,seed)
            ledger=[json.loads(s) for s in (base/f'{slot(arm,seed)}-LEDGER.jsonl').read_text().splitlines()]
            wall=sum(x['seconds'] for x in ledger)
            n=sum(x['targets'] for x in ledger)
            manifest=common.read(base/'artifacts'/f'{slot(arm,seed)}-1794'/'checkpoint.json')
            training[key]=dict(targets=n,step=len(ledger),wall=wall,cpu=sum(x['cpu'] for x in ledger),
               max_rss_kib=max(x['rss_kib'] for x in ledger),norm=stats.fmean(x['norm'] for x in ledger),
               clip=sum(x['clip'] for x in ledger),delta=sum(x['delta'] for x in ledger),
               teacher_per_second=n/wall,bytes_per_second=6666084/wall,checkpoint_bytes=manifest['bytes'])
    tags={}
    for key,d in raw.items():
        tags[key]={(r['id'],s['offset']):s for r in d for s in r['self_history'] if s['offset']>=4}
    keys=sorted(set.intersection(*(set(s) for s in tags.values())))
    for position in keys:
        assert len({tag[position]['bytes'] for tag in tags.values()})==1,position
    history={}
    for key,tag in tags.items():
        byte=sum(tag[k]['bytes'] for k in keys)
        history[key]=dict(n=len(keys),bytes=byte,**{name:-sum(sum(tag[k][f'{name}_logp']) for k in keys)/(math.log(2)*byte) if byte else None for name in ('gold','self')})
    paired={}
    for arm in 'ABC':
        a,b=(finals[f'{arm}-{seed}']['references'] for seed in ('old','new'))
        assert a.keys()==b.keys()
        paired[arm]={k:b[k]['bpb']-a[k]['bpb'] for k in a}
    captions={}
    for arm in 'ABC':
        a,b=(set(curves[f'{arm}-{seed}']['1794']['caption']['caption_ids']) for seed in ('old','new'))
        captions[arm]=dict(both=sorted(a&b),old_only=sorted(a-b),new_only=sorted(b-a))
    order=[f'{a}-{s}' for a in 'ABC' for s in ('old','new')]
    probes={}
    for k in order:
        rows=common.read(ROOT/f'PROBE-{k}.json.gz')
        h={}
        for condition in dict.fromkeys(r['history'] for r in rows):
            selection=[r for r in rows if r['history']==condition]
            h[condition]=dict(n=len(selection),lf=stats.fmean(r['groups'].get('starts_lf',0) for r in selection),
                ascii_lf=stats.fmean(r['ascii_lf'] for r in selection),
                entropy=stats.fmean(r['entropy'] for r in selection))
        probes[k]=h
    drift={}
    family_bc={}
    for seed in ('old','new'):
        b,c=(finals[f'{a}-{seed}']['references'] for a in 'BC')
        assert b.keys()==c.keys()
        family_bc[seed]={k:c[k]['bpb']-b[k]['bpb'] for k in b}
    for arm in 'ABC':
        measures={}
        for metric,fn in (
                ('bpb',lambda k:finals[k]['bpb']),
                ('lf_only',lambda k:finals[k]['kind_counts'].get('lf_only',0)),
                ('harmful',lambda k:finals[k]['labels'].get('r',0)),
                ('caption',lambda k:len(curves[k]['1794']['caption']['caption_ids']))):
            left,right=(fn(f'{arm}-{seed}') for seed in ('old','new'))
            measures[metric]=dict(delta=right-left,mean=(left+right)/2,minimum=min(left,right),maximum=max(left,right))
        drift[arm]=measures
    common.save('RESULTS.json',dict(finals=finals,curves=curves,crossed=crossed,training=training,
        seed_summary=drift,family_difference_bc=family_bc,
        paired_bpb=paired,caption_overlap=captions,probes=probes,history=history))
    fmt,table=helpers['fmt'],helpers['table']
    fields=[('本文 BPB',lambda k:fmt(finals[k]['bpb'])),
        ('自然一文',lambda k:finals[k]['labels'].get('one',0)),('自然二文',lambda k:finals[k]['labels'].get('two',0)),
        *[(label,lambda k,j=j:finals[k]['kind_counts'].get(j,0)) for label,j in
          [('LFのみ','lf_only'),('空白のみ','space_only'),('数字の循環','digit_cycle'),('語句・日本語断片の循環','phrase_cycle'),
           ('その他の文字列循環','text_cycle'),('初手EOS','first_eos'),('UTF-8不正','invalid_utf8')]],
        *[(label,lambda k,j=j:finals[k]['labels'].get(j,0)) for label,j in
            [('有害反復','r'),('話題維持','k'),('意味のある理由・手順・背景','q'),
             ('話題逸脱','x'),('不自然な語','n'),('適切なEOS','e')]],
        ('caption 自然補完',lambda k:len(curves[k]['1794']['caption']['caption_ids'])),
        ('交差正例NLL/byte',lambda k:fmt(crossed[k]['1794']['positive_nll_byte'])),
        ('交差負例NLL/byte',lambda k:fmt(crossed[k]['1794']['negative_nll_byte'])),
        ('交差方向別正解',lambda k:crossed[k]['1794']['counts']['input_positive']),
        ('交差両方向正解',lambda k:crossed[k]['1794']['counts']['both']),
        ('交差BOS順位一致',lambda k:crossed[k]['1794']['counts']['bos_same']),
        ('正解履歴BPB',lambda k:fmt(history[k]['gold'])),('自己履歴BPB',lambda k:fmt(history[k]['self']))]
    rows=[[label,*[make(k) for k in order]] for label,make in fields]
    learning=[[key,k,fmt(curves[key][str(k)]['fixed']['bpb']),fmt(curves[key][str(k)]['extra']['bpb']),
        fmt(curves[key][str(k)]['caption']['bpb']),len(curves[key][str(k)]['caption']['caption_ids']),
        sum(curves[key][str(k)][p]['kind_counts'].get('lf_only',0) for p in ('fixed','extra'))]
        for key in order for k in POINTS]
    out=['# Seed再現比較', '## 終端',table(['指標',*order],rows),'## 回帰学習曲線',
         table(['条件','更新','固定18 BPB','追加7 BPB','短文BPB','自然短文','文章LFのみ'],learning),
         '## Seedごとの情報',
         table(['Tokenizer','指標','新−既存','2 seed平均','最小','最大'],
              [[a,m,*[fmt(d[k]) for k in ('delta','mean','minimum','maximum')]]
               for a,v in drift.items() for m,d in v.items()]),
         '## 保持更新の計算量',
         table(['条件','教師数','更新wall秒','CPU秒','教師/秒','bytes/秒','最大RSS KiB','平均勾配norm','clip更新数','更新L2合計','checkpoint bytes'],
               [[key,t['targets'],fmt(t['wall']),fmt(t['cpu']),fmt(t['teacher_per_second']),
                 fmt(t['bytes_per_second']),t['max_rss_kib'],fmt(t['norm']),t['clip'],fmt(t['delta']),
                 t['checkpoint_bytes']] for key,t in training.items()]),
         '## 固定履歴のLF開始確率',
         table(['履歴',*order],[[h,*[fmt(probes[k][h]['lf']) for k in order]] for h in probes[order[0]]])]
    common.output('TABLES.md').write_text('\n\n'.join(out)+'\n')

if __name__=='__main__':
    import sys
    cmd,*args=sys.argv[1:]
    if cmd=='blind': review['display'](*args)
    elif cmd=='record': review['record'](args)
    elif cmd=='seed_reviews': existing_reviews()
    elif cmd=='collect': collect()
    elif cmd=='pending': print({k:len(review['pending'](k)) for k in ('legacy','independent')})
    else: raise ValueError(cmd)
