"""Deterministic comparison on held-out and regression traces."""
import collections
import gzip
import json
import math
import statistics
import unicodedata
from weights import ROOT,OLD,BASE,PARENT,PIECES,load,save
from review import rows

def avg(a):
    a=list(a)
    return statistics.mean(a) if a else None

def run_start(seq,ids,n=4):
    streak=0
    longest=0
    start=None
    for i,t in enumerate(seq):
        streak=streak+1 if t in ids else 0
        longest=max(longest,streak)
        if start is None and streak==n:start=i-n+1
    return start,longest

def details(row,reviews):
    seq=row['generated']
    nll=[-lp for t,lp in zip(row['gold'],row['ref'],strict=True) if t>=6 and t!=16]
    rates=reviews.get(row['id'],{})
    return dict(id=row['id'],panel=row['panel'],body_nll=avg(nll),body_positions=len(nll),reason=rates.get('reason'),
        one=bool(rates.get('one')),two=bool(rates.get('two')),topic=bool(rates.get('topic')),
        caption=bool(rates.get('caption')),harmful=bool(rates.get('harmful')),drift=bool(rates.get('drift',rates.get('off_topic'))),
        proper_end=bool(rates.get('proper_end',rates.get('natural_end'))),stop=row['stop'],first=row['first'],repeat=row['repeat'],
        harmful_onset_candidate=(row['repeat']['repeatStart'] if rates.get('harmful') and row['repeat'] else None),
        ascii=seq.count(38),lf=seq.count(16),digits=sum(54<=t<=63 for t in seq),signs=sum(t in PUNCT for t in seq),
        only_blank=bool(row['text']) and not row['text'].strip(),tokens=len(seq),empty=row['text']=='',
        runs={k:run_start(seq,v) for k,v in [('ascii',{38}),('lf',{16}),('mixed',{38,16})]},
        self_ascii=avg(s['space'] for s in row['steps']),self_lf=avg(s['lf'] for s in row['steps']),
        entropy=avg(s.get('entropy') for s in row['steps'] if s.get('entropy') is not None),
        first_top1=row['steps'][0]['top'][0][1])

def aggregate(ds):
    n=sum(x['tokens'] for x in ds)
    pos=sum(r['body_positions'] for r in ds)
    num=lambda k:sum(r[k] for r in ds)
    obj=dict(n=len(ds),nll=math.fsum((r['body_nll'] or 0.)*r['body_positions'] for r in ds)/pos if pos else None,
         tokens=n,body_positions=pos,ascii=num('ascii')/n,lf=num('lf')/n,digits=num('digits')/n,signs=num('signs')/n,
         harmful=num('harmful'),only_blank=num('only_blank'),empty=num('empty'),one=num('one'),two=num('two'),
         topic=num('topic'),drift=num('drift'),caption=num('caption'),proper_end=num('proper_end'),
         eos=sum(r['stop']=='EOS' for r in ds),repeat4=sum(r['repeat'] is not None for r in ds),
         first4_median=statistics.median(q) if (q:=[r['repeat']['repeatStart'] for r in ds if r['repeat'] is not None]) else None,
         entropy=avg(r['entropy'] for r in ds if r['entropy'] is not None),
         max_lf=max(r['runs']['lf'][1] for r in ds),max_ascii=max(r['runs']['ascii'][1] for r in ds))
    return obj

def paired(data):
    hits=0
    eos_removed=0
    good=0
    metrics={n:collections.defaultdict(list) for n in data}
    for key in next(iter(data.values())):
        lines={n:m[key] for n,m in data.items()}
        assert len({tuple(r['gold']) for r in lines.values()})==1
        if any(r['first'] is None for r in lines.values()):continue
        first=max(r['first'] for r in lines.values())
        end=min([len(r['gold']) for r in lines.values()]+[r['first']+32 for r in lines.values()])
        seen=False
        for i in range(first,end):
            missing=[r for r in lines.values() if i>=len(r['steps'])]
            if missing:
                eos_removed+=any(r['stop']=='EOS' for r in missing)
                continue
            hits+=1
            seen=True
            for name,r in lines.items():
                p=r['steps'][i]
                for k,v in [('ref',-r['ref'][i]),('self',-p['ref']),('gap',r['ref'][i]-p['ref']),
                            ('p_self_lf',p['lf']),('p_self_ascii',p['space'])]:
                    metrics[name][k].append(v)
        good+=seen
    return dict(positions=hits,cases=good,eos_removed=eos_removed,states={k:{n:avg(v) for n,v in m.items()} for k,m in metrics.items()})

def main():
    plan=load(ROOT/'PLAN.json')
    ratings=load(ROOT/'REVIEW.json')
    orig=load(OLD/'REVIEW.json')
    base_ratings=load(BASE/'prose-depth/REVIEW.json')['A-985']
    successes={k for k,v in base_ratings.items() if v['caption']}
    history21={f'stair:{n}' for n in (709013,164607,780709,54096,363439,468221,705596,808794,269737,728815,314944,
                    822181,287488,372931,90795,293007,322805,401499,526115,346709,337807)}
    previous=load(BASE/'prose-development/REVIEW.json')
    starting=previous['A-985'] | previous['holdout-985'] | orig['holdout-start']
    p135=load(PARENT/'REVIEW.json')
    starting.update(p135['heldout-start'])
    places={}
    aggregate_by_state={}
    for label in ['A-985','A-1471','A-1959','A-2935','B-1471','C-1471','B-1959','C-1959','B-2935','C-2935','heldout-start','heldout-A','heldout-B','heldout-C']:
        panel=collections.defaultdict(list)
        rs=rows(label)
        rr=ratings.get(label,{})
        if label=='A-985':rr=starting
        elif label.startswith('A-'):
            rr=orig[label.replace('A-','B-')] | p135.get(label,{}) | rr
            if label=='A-2935':rr.update(orig['holdout-B'] | p135['heldout-A'])
        for row in rs:
            assert row['panel']=='train' or row['id'] in rr,(label,row['id'])
            panel[row['panel']].append(details(row,rr))
        places[label]={d['id']:d for group in panel.values() for d in group}
        aggregate_by_state[label]={k:aggregate(v) for k,v in panel.items()}
        if 'caption' in panel:
            got={r['id'] for r in panel['caption'] if r['caption']}
            aggregate_by_state[label]['caption'].update(kept17=len(got&successes),historic21=len(got&history21),
                                                       lost17=sorted(successes-got),new17=sorted(got-successes))
    hold={n:load(ROOT/f'heldout-{n}.json.gz') for n in ('start','A','B','C')}
    matched=paired({n:{r['id']:r for r in p['rows']} for n,p in hold.items() if n!='start'})
    fixed={}
    short={}
    openings={}
    for name in ('start','A','B','C','A-1959','B-1959','C-1959'):
        diag=load(ROOT/f'DIAG-{name}.json')
        short[name]=avg(lp for q in diag['short'] for t,lp in zip(q['gold'],q['nll'],strict=True) if t>=6 and t!=16)
        categories=collections.defaultdict(list)
        for r in diag['histories']:categories[r['id'].split(':')[-1]].append(r)
        fixed[name]={k:{m:avg(r[m] for r in rs) for m in ('space','lf','eos','entropy')} for k,rs in categories.items()}
        if 'opening' not in diag:continue
        rs=diag['opening']
        keys=rs[0]['positions']
        nll={k:[r['nll'][i] for r in rs for i in r['positions'][k]] for k in keys}
        histories={k:avg(x for r in rs for x in r['histories'][k]['nll']) for k in ('correct','unrelated','short')}
        lens={k:avg(r['histories'][k]['length'] for r in rs) for k in histories}
        openings[name]=dict(openings={k:dict(nll=avg(vals),count=len(vals)) for k,vals in nll.items()},
                            context=histories,context_prefix_lengths=lens)
    b={r['id']:r for r in load(ROOT/'DIAG-B.json')['opening']}
    c={r['id']:r for r in load(ROOT/'DIAG-C.json')['opening']}
    contrasts={}
    for k in ('first_token','first1','first4','first8','rest','whole'):
        d={}
        for key in b:
            assert b[key]['positions'][k]==c[key]['positions'][k]
            ix=b[key]['positions'][k]
            if ix:d[key]=avg(c[key]['nll'][i]-b[key]['nll'][i] for i in ix)
        contrasts[k]=dict(C_minus_B=d,better=sum(x<0 for x in d.values()),worse=sum(x>0 for x in d.values()))
    def ledger(path):
        return [json.loads(s) for s in path.read_text().splitlines()]
    run={'A':ledger(OLD/'LEDGER.jsonl')}
    run.update({n:ledger(ROOT/f'{n}-LEDGER.jsonl') for n in 'BC'})
    opt={}
    for arm,log in run.items():
        out={}
        for k in (1471,1959,2935):
            selection=[r for r in log if r['step']<=k]
            total=sum(r['targets'] for r in selection)
            seconds=math.fsum(r['wall'] for r in selection)
            out[str(k)]=dict(n=total,steps=len(selection),weighted_ce=math.fsum(r['loss']*r['targets'] for r in selection)/total,
                ordinary_ce=math.fsum(r.get('unweighted',r['loss'])*r['targets'] for r in selection)/total,
                moved=math.fsum(r.get('moved',0.) for r in selection),gradient_mean=avg(r['norm'] for r in selection),
                clips=sum(r['clip'] for r in selection),update_path=math.fsum(r['delta'] for r in selection),
                wall=seconds,cpu=math.fsum(r['cpu'] for r in selection),teachers_per_sec=total/seconds,
                rss_KiB=max(r['rss_KiB'] for r in selection))
        opt[arm]=out
    save(ROOT/'RESULTS.json',dict(states=aggregate_by_state,matched=matched,probes=fixed,short_body=short,optimizer=opt,opening=openings,opening_paired=contrasts))
    save(ROOT/'CASES.json',places)
    table=['|状態|独立本文NLL|一文／二文|空白・LFのみ|有害反復|ASCII空白|LF|数字|自然な終端|',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for n in hold:
        v=aggregate_by_state['heldout-'+n]['signal-holdout']
        table.append(f"|{n}|{v['nll']:.5f}|{v['one']}／{v['two']}|{v['only_blank']}/{v['n']}|{v['harmful']}/{v['n']}|{v['ascii']:.2%}|{v['lf']:.2%}|{v['digits']:.2%}|{v['proper_end']}|")
    table.extend(['','|回帰状態|固定18 NLL|追加7 NLL|旧24 NLL|旧34 NLL|旧31 NLL|caption|開始17保持|短文本文NLL|',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|'])
    for key in list(aggregate_by_state)[:10]:
        r=aggregate_by_state[key]
        vals=[f"{r[k]['nll']:.5f}" if k in r else '—' for k in ('fixed','extra','depth24','independent','ratio-heldout')]
        c=r['caption']
        ss=short['start'] if key=='A-985' else short.get(key,short.get(key.split('-')[0]) if key.endswith('2935') else None)
        table.append(f"|{key}|"+'|'.join(vals)+f"|{c['caption']}/32|{c['kept17']}/17|"+(f"{ss:.5f}" if ss is not None else '—')+'|')
    table.extend(['','|次文の本文予測|先頭1 NLL|先頭4 NLL|先頭8 NLL|残りの本文NLL|正履歴|異話題履歴|短縮履歴|',
                  '|---|---:|---:|---:|---:|---:|---:|---:|'])
    for name,obj in openings.items():
        vals=[obj['openings'][k]['nll'] for k in ('first1','first4','first8','rest')]+[obj['context'][k] for k in ('correct','unrelated','short')]
        table.append(f'|{name}|'+ '|'.join(f'{v:.6f}' for v in vals)+'|')
    (ROOT/'TABLES.md').write_text('\n'.join(table)+'\n')

PUNCT={i for i,p in enumerate(PIECES) if (t:=p.decode(errors='replace'))
       and all(unicodedata.category(c).startswith('P') for c in t)}

if __name__=='__main__':main()
