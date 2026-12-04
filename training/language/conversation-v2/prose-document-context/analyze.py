"""Generate reproducible tables from frozen raw evaluation and semantic judgments."""
import collections
import math
import runpy
import sys
from study import ROOT,PARENT,common
from verify import ledger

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
    return {p:summary['panel']([r for r in rows if r['panel']==p],ratings)
            for p in sorted({r['panel'] for r in rows})}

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
    for arm in 'AB':
        logs=ledger(PREV if arm=='A' else ROOT,arm)
        ratings=common.read((PREV if arm=='A' else ROOT)/'CASES.json')[f'EVAL-{arm}-1794.json.gz']
        natural=[key for key,row in ratings.items() if key.startswith('stair:') and ':' not in key[6:] and 'c' in row['tags']]
        result[arm]=dict(final=panels(arm,1794,True)['independent'],
                         curves={k:panels(arm,k) for k in points},
                         cross={k:summary['cross'](panel_file('CROSS',arm,k)) for k in points},
                         diagnostic=diagnostic(panel_file('DIAG',arm,1794,True)),
                         caption_ids=sorted(natural),
                         legacy_diagnostics={k:diagnostic(p) for k in points if (p:=panel_file('DIAG',arm,k)).exists()},
                         resources=dict(wall=sum(x['seconds'] for x in logs),cpu=sum(x['cpu'] for x in logs),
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
      ('自然caption',lambda a:len(a['caption_ids'])),
      ('正常履歴BPB',lambda a:fmt(a['diagnostic']['normal']['bpb'])),
      ('短縮履歴に対する正常履歴の利得BPB',lambda a:fmt(a['diagnostic']['benefit_short'])),
      ('別話題に対する正常履歴の利得BPB',lambda a:fmt(a['diagnostic']['benefit_other'])),
      ('交差両方向正解',lambda a:a['cross'][1794]['counts']['both'])]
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
