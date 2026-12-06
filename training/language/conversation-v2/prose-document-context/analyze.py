"""Generate reproducible tables from frozen raw evaluation and semantic judgments."""
import collections
import math
import runpy
import re
import sys
from statistics import fmean
from study import ROOT,PARENT,common
import json

PREV=ROOT.parent/'prose-tokenizer-seeds'
review=runpy.run_path(str(PARENT/'assess.py'))
summary=runpy.run_path(str(PARENT/'summarize.py'))
points=(0,448,897,1347,1794)

def panel_file(kind,arm,step,independent=False):
    folder=PREV if arm=='A' and not independent and kind in {'EVAL','CROSS'} else ROOT
    suffix='-independent' if independent else ''
    return folder/f'{kind}-{arm}-{step}{suffix}.json.gz'

def panels(arm,step,independent=False):
    path=panel_file('EVAL',arm,step,independent)
    rows=common.read(path)
    ratings=common.read(path.parent/'CASES.json')[path.name]
    out={}
    for panel in sorted({r['panel'] for r in rows}):
        data=[r for r in rows if r['panel']==panel]
        stats=summary['panel'](data,ratings)
        stats['outputs']={}
        for row in data:
            raw=bytes.fromhex(row['rawBytesHex'])
            text=row['text'] or ''
            repeat=summary['repeat_text'](text)
            stats['outputs'][row['id']]=dict(
                lf_only=bool(raw) and not raw.strip(b'\n'),
                space_only=bool(raw) and not raw.strip(b' '),
                first_eos=row['tokens']==[2],
                digit_cycle=bool(re.search(r'[0-9０-９]{8,}',text) or (repeat and any(c.isdecimal() for c in repeat['unit']))),
                phrase_cycle=bool(repeat and len(repeat['unit'])>1 and re.search(r'[ぁ-んァ-ン一-龯]',repeat['unit'])))
        stats['phenotypes']={k:sum(v[k] for v in stats['outputs'].values()) for k in next(iter(stats['outputs'].values()))}
        out[panel]=stats
    return out

def diagnostic(path):
    rows=common.read(path)
    measures={}
    for label in ('normal','short','other'):
        scores=[r['profiles'][label]['logp'] for r in rows]
        total=sum(len(s) for s in scores)
        nll=-sum(sum(s) for s in scores)
        measures[label]=dict(nll=nll/total,bpb=nll/math.log(2)/sum(len(bytes.fromhex(r['gold_bytes'])) for r in rows),
              onset={str(k):-sum(sum(s[:k]) for s in scores)/sum(min(k,len(s)) for s in scores) for k in (1,4,8)})
    normal=measures['normal']['bpb']
    measures['benefit_short']=measures['short']['bpb']-normal
    measures['benefit_other']=measures['other']['bpb']-normal
    measures['matched_length']=sum(len(r['prefix'])==len(r['other']) for r in rows)
    measures['families']=len(rows)
    matched=[r for r in rows if len(r['prefix'])==len(r['other'])]
    n=sum(len(bytes.fromhex(r['gold_bytes'])) for r in matched)
    measures['matched_length_benefit_other']=sum(
        sum(r['profiles']['normal']['logp'])-sum(r['profiles']['other']['logp']) for r in matched
    )/(math.log(2)*n) if n else None
    measures['family_gains']={r['id']:{
        c:(sum(r['profiles']['normal']['logp'])-sum(r['profiles'][c]['logp']))/math.log(2)/len(bytes.fromhex(r['gold_bytes']))
        for c in ('short','other')} for r in rows}
    return measures

def self_history():
    d={}
    for arm in 'AB':
        d[arm]={(r['id'],s['offset']):s for r in common.read(panel_file('EVAL',arm,1794,True))
                for s in r['self_history'] if s['offset']>0}
    shared=sorted(d['A'].keys()&d['B'].keys())
    size=sum(d['A'][k]['bytes'] for k in shared)
    assert all(d['A'][k]['bytes']==d['B'][k]['bytes'] for k in shared)
    return {arm:dict(positions=len(shared),bytes=size,
                     **{mode:-sum(sum(d[arm][k][mode+'_logp']) for k in shared)/math.log(2)/size if size else None
                        for mode in ('gold','self')}) for arm in 'AB'}

def collect():
    review['judgments']()
    result={}
    references=common.read(ROOT/'CAPTION_REFERENCES.json')
    for arm in 'AB':
        folder=PREV if arm=="A" else ROOT
        logs=[json.loads(row) for row in (folder/f"{arm}-LEDGER.jsonl").read_text().splitlines()]
        archive=common.read((PREV if arm=='A' else ROOT)/'CASES.json')
        caption_ids={}
        for k in points:
            ratings=archive[f'EVAL-{arm}-{k}.json.gz']
            caption_ids[k]=sorted(key for key,row in ratings.items()
                        if key.startswith('stair:') and ':' not in key[6:] and 'c' in row['tags'])
        overlap={k:{ref:sorted(set(ids)&set(x['ids'])) for ref,x in references.items()}
                 for k,ids in caption_ids.items()}
        result[arm]=dict(final=panels(arm,1794,True)['independent'],
                         curves={k:panels(arm,k) for k in points},
                         cross={k:summary['cross'](panel_file('CROSS',arm,k)) for k in points},
                         diagnostic=diagnostic(panel_file('DIAG',arm,1794,True)),
                         caption_ids=caption_ids[1794],caption_curve=caption_ids,caption_overlap=overlap,
                         legacy_diagnostics={k:diagnostic(p) for k in points if (p:=panel_file('DIAG',arm,k)).exists()},
                         progress={k:dict(bytes=logs[k-1]['cumulative'] if k else 0,
                            teacher=sum(x['targets'] for x in logs[:k]),
                            loss=logs[k-1]['loss'] if k else None,
                            gradient_norm=logs[k-1]['norm'] if k else None,
                            update=logs[k-1]['delta'] if k else None,
                            clip_rate=sum(x['clip'] for x in logs[:k])/k if k else None) for k in points},
                         resources=dict(mean_grad_norm=fmean(x['norm'] for x in logs),
                            gradient_clip_rate=fmean(x['clip'] for x in logs),wall=sum(x['seconds'] for x in logs),cpu=sum(x['cpu'] for x in logs),
                            max_rss_kib=max(x['rss_kib'] for x in logs),clip=sum(x['clip'] for x in logs),
                            update_l2=sum(x['delta'] for x in logs)))
    result['self_history']=self_history()
    common.save('RESULTS.json',result)
    fmt,table=summary['fmt'],summary['table']
    metrics=[
      ('独立39本文BPB',lambda a:fmt(a['final']['bpb'])),
      ('自然な新規一文',lambda a:a['final']['labels'].get('one',0)),
      ('自然な新規二文',lambda a:a['final']['labels'].get('two',0)),
      ('有害反復',lambda a:a['final']['labels'].get('r',0)),
      ('話題維持',lambda a:a['final']['labels'].get('k',0)),
      ('適切なEOS',lambda a:a['final']['labels'].get('e',0)),
      *[(label,lambda a,k=k:a['final']['phenotypes'][k]) for label,k in (
          ('LFのみ','lf_only'),('空白のみ','space_only'),('数字循環','digit_cycle'),
          ('日本語の語句・断片循環','phrase_cycle'),('初手EOS','first_eos'))],
      ('自然caption',lambda a:len(a['caption_ids'])),
      ('旧17件と重複',lambda a:len(a['caption_overlap'][1794]['old17'])),
      ('旧21件と重複',lambda a:len(a['caption_overlap'][1794]['old21'])),
      ('正常履歴BPB',lambda a:fmt(a['diagnostic']['normal']['bpb'])),
      ('短縮履歴に対する正常履歴の利得BPB',lambda a:fmt(a['diagnostic']['benefit_short'])),
      ('別話題に対する正常履歴の利得BPB',lambda a:fmt(a['diagnostic']['benefit_other'])),
      ('同じ長さの別話題に対する正常履歴の利得BPB',lambda a:fmt(a['diagnostic']['matched_length_benefit_other'])),
      *[(f'正常履歴での先頭{k} token NLL',lambda a,k=k:fmt(a['diagnostic']['normal']['onset'][str(k)])) for k in (1,4,8)],
      ('交差両方向正解',lambda a:a['cross'][1794]['counts']['both']),
      ('交差入力交換による逆転',lambda a:a['cross'][1794]['counts']['rank_swaps']),
      ('交差BOS順位一致',lambda a:a['cross'][1794]['counts']['bos_same'])]
    out=['# 文書先行文脈の比較',table(['指標','A','B'],[[name,f(result['A']),f(result['B'])] for name,f in metrics]),
      '## 回帰曲線',table(['条件','更新','固定本文BPB','追加本文BPB','caption自然補完','交差選択（両方向）'],
          [[arm,k,fmt(result[arm]['curves'][k]['fixed']['bpb']),fmt(result[arm]['curves'][k]['extra']['bpb']),
             result[arm]['curves'][k]['caption']['labels'].get('c',0),result[arm]['cross'][k]['counts']['both']]
             for arm in 'AB' for k in points])]
    common.output('TABLES.md').write_text('\n\n'.join(out)+'\n')

if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='blind':
        review['display'](*args)
    elif cmd=='record':
        review['record'](args)
    elif cmd=='collect':
        collect()
    elif cmd=='pending':
        print({k:len(review['pending'](k)) for k in ('legacy','independent')})
