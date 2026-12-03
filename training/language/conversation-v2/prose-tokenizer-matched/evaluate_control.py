"""Aggregate the trained C model against the archived A/B evaluations."""
from collections import Counter
from statistics import fmean, median
import math
import runpy
from study import PARENT, ROOT, common, runner, load_tokenizer

review = runpy.run_path(str(PARENT/'assess.py'))
summary = runpy.run_path(str(PARENT/'summarize.py'))

def semantic():
    return review['judgments']()

def diagnostics():
    enc,pieces,_=load_tokenizer('B')
    old=runpy.run_path(str(PARENT/'preflight.py'))
    items=common.read(ROOT/'DEV.json')
    stats=Counter()
    units={k:Counter() for k in ('compound','katakana','phrase')}
    for row in items:
        if row['panel']!='independent':
            continue
        text=row['prefix']+row['gold']
        raw=text.encode()
        tokens,bounds=old['decomposition'](enc,pieces,text)
        stats.update(tokens=len(tokens),bytes=len(raw),chars=len(text),
            fallback=sum(6<=t<262 and pieces[t][0]>=128 for t in tokens))
        for key in units:
            for needle in old[dict(compound='COMPOUNDS',katakana='KATAKANA',phrase='PHRASES')[key]]:
                for a,b in old['occurrences'](raw,needle.encode()):
                    units[key]['seen']+=1
                    inside=any(a<pos<b for pos in bounds)
                    units[key]['split']+=inside
                    units[key]['one']+=a in bounds and b in bounds and not inside
    train=common.read(PARENT/'TRAIN.json.gz')
    longs=sorted((k for k,r in train.items() if len(r['text'])>=300),key=lambda k:common.sha(k.encode()))[:96]
    context={k:len(b''.join(pieces[t] for t in enc(train[k]['text'])[:256]).decode(errors='ignore')) for k in longs}
    freq=Counter(t for b in common.read(ROOT/'SCHEDULE.json.gz') for r in b['rows'] for t in r[4][1:])
    common.save('TOKENIZER_DIAGNOSTICS.json',dict(stats=stats, units=units,context=context,median_context=median(context.values()),
        train_frequency=freq, unused=sum(freq[i]==0 for i in range(6,3997)), rare5=sum(freq[i]<=5 for i in range(6,3997))))

def main():
    labels=semantic()
    saved=common.read(PARENT/'RESULTS.json')
    points=common.read(ROOT/'BUDGET.json')['points']
    end=points[-1]
    curves={}
    crossed={}
    for k in points:
        name=f'EVAL-B-{k}.json.gz'
        rows=common.read(ROOT/name)
        curves[str(k)]={q:summary['panel']([r for r in rows if r['panel']==q],labels[name])
                        for q in ('fixed','extra','caption','boundary')}
        crossed[str(k)]=summary['cross'](ROOT/f'CROSS-B-{k}.json.gz')
    name=f'EVAL-B-{end}-independent.json.gz'
    rows=common.read(ROOT/name)
    independent=summary['panel'](rows,labels[name])
    old_rows=common.read(PARENT/f'EVAL-B-{end}-independent.json.gz')
    assert [(r['id'],r['prefix_bytes'],r['gold_bytes']) for r in rows]==[
            (r['id'],r['prefix_bytes'],r['gold_bytes']) for r in old_rows]
    left={r['id']:r for r in old_rows}
    native={r['id'] for r in rows if not r['forced'] and not left[r['id']]['forced']}
    native_bpb={}
    for arm,rs in [('B',old_rows),('C',rows)]:
        native_bpb[arm]=summary['panel']([r for r in rs if r['id'] in native],
            (labels[name] if arm=='C' else common.read(PARENT/'CASES.json')[name]))['bpb']
    log=[__import__('json').loads(line) for line in (ROOT/'B-LEDGER.jsonl').read_text().splitlines()]
    wall=sum(x['seconds'] for x in log)
    training=dict(steps=len(log),teacher=sum(r['targets'] for r in log),seconds=wall,
       cpu=sum(r['cpu'] for r in log),clip=sum(r['clip'] for r in log),ram_kib=max(r['rss_kib'] for r in log),
       raw_bytes=sum(r['byte_count'] for r in log), avg_norm=fmean(r['norm'] for r in log))
    same_history=summary['common_history']({'A':old_rows,'B':rows},minimum_offset=4)
    results=dict(curves=curves,crossed=crossed,independent=independent,training=training,
        joint_natural_boundary=dict(ids=sorted(native),bpb=native_bpb),
        history_BC=same_history,
        paired_independent_bpb_delta={k:v['bpb']-saved['panels'][name]['independent']['references'][k]['bpb']
                                     for k,v in independent['references'].items()})
    common.save('RESULTS.json',results)
    table=summary['table']
    fmt=summary['fmt']
    panels=[saved['panels'][f'EVAL-{a}-{end}-independent.json.gz']['independent'] for a in 'AB']+[independent]
    capture=[saved['panels'][f'EVAL-{a}-{end}.json.gz']['caption'] for a in 'AB']+[curves[str(end)]['caption']]
    ranks=[saved['crossed'][f'CROSS-{a}-{end}.json.gz'] for a in 'AB']+[crossed[str(end)]]
    rows=[]
    for a,stat,cap,rank in zip('ABC',panels,capture,ranks,strict=True):
        g=stat['labels']
        rows.append([a,fmt(stat['bpb']),g.get('one',0),g.get('two',0),g.get('r',0),g.get('w',0),g.get('v',0),
                     cap['labels'].get('c',0),rank['counts']['input_positive'],rank['counts']['both'],rank['counts']['rank_swaps'],
                     fmt(rank['positive_nll_byte']),fmt(rank['negative_nll_byte'])])
    detail=[[k,*[fmt(curves[str(k)][q]['bpb']) for q in ('fixed','extra','caption')],
         curves[str(k)]['caption']['labels'].get('c',0),crossed[str(k)]['counts']['both']] for k in points]
    md=['# 同じ語彙資料を使った比較','## 終端',
        table(['条件','独立 BPB','一文/32','二文/32','有害反復/32','空・空白のみ/32','不正UTF8/32','自然caption/32',
         '正例選択/36','両方向/18','順位逆転/18','正例NLL/byte','負例NLL/byte'],rows),
        '## Cの学習曲線',table(['更新','固定18 BPB','追加7 BPB','caption32 BPB','自然caption','交差両方向'],detail)]
    common.output('TABLES.md').write_text('\n\n'.join(md)+'\n')

if __name__=='__main__':
    import sys
    op,*args=sys.argv[1:]
    if op=='blind':review['display'](*args)
    elif op=='record':review['record'](args)
    elif op=='diagnostics':diagnostics()
    elif op=='aggregate':main()
    else:raise ValueError(op)
