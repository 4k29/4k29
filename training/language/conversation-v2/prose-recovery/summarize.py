"""Aggregate paired reference positions, decoded outcomes, and optimizer evidence."""
import statistics
from review import *

def mean(xs):
    return statistics.fmean(xs) if xs else None

def max_run(seq, token):
    best=n=0
    for t in seq:
        n=n+1 if t==token else 0
        best=max(best,n)
    return best

def paired(archives):
    shared=None
    for rows in archives:
        positions={(r['id'],i) for r in rows for i,s in enumerate(r['steps'])
                   if i<len(r['ref']) and s['ref'] is not None and r['generated'][i]!=2}
        shared=positions if shared is None else shared&positions
    out=[]
    for rows in archives:
        by_id={r['id']:r for r in rows}
        ref=-mean([by_id[k]['ref'][i] for k,i in sorted(shared)])
        own=-mean([by_id[k]['steps'][i]['ref'] for k,i in sorted(shared)])
        out.append(dict(n=len(shared),total_reference=sum(len(r['ref']) for r in rows),teacher_forced=ref,
                        self_history=own,gap=own-ref))
    return out

def aggregate(rows,judgments,fixed=False):
    counts=collections.Counter()
    histogram=collections.Counter()
    nll=[]
    collapsed=[]
    rs=[]
    for row in rows:
        k=row['id']+(':'+row['condition'] if fixed else '')
        rating=judgments.get(k,{})
        seq=row['generated']
        histogram.update(seq)
        counts.update({field:int(rating.get(field,False)) for field in
                       ('one','two','topic','caption','harmful','drift','proper_end')})
        counts['format_only']+=bool(seq) and not (set(seq)-SPACE-{2}) and bool(set(seq)&SPACE)
        counts['EOS']+=row['stop']=='EOS'
        if fixed:counts['post_nonformat_4gram']+=bool(rating.get('post_nonformat_4gram'))
        counts['lf_run_max']=max(counts['lf_run_max'],max_run(seq,16))
        counts['space_run_max']=max(counts['space_run_max'],max_run(seq,38))
        nll.extend(-x for x in row.get('ref',row.get('logp',[])))
        collapsed.extend(-x for x in row.get('collapsed_logp') or [])
        if fixed and row['first_nonformat'] is not None:rs.append(row['first_nonformat'])
    n=sum(histogram.values())
    return dict(rows=len(rows),counts=dict(counts),nll=mean(nll),collapsed_nll=mean(collapsed),
                reference_tokens=len(nll),lf=histogram[16]/n,space=histogram[38]/n,
                digits=sum(histogram[t] for t in range(54,64))/n,
                first_EOS=mean([r['steps'][0]['eos'] for r in rows]),
                first_LF=mean([r['steps'][0]['lf'] for r in rows]),first_space=mean([r['steps'][0]['space'] for r in rows]),
                entropy=mean([step['entropy'] for r in rows for step in r['steps']]),
                first_nonformat_count=len(rs),first_nonformat_mean=mean(rs),
                first_gold_prob=mean([math.exp(r['logp'][0]) for r in rows if r.get('logp')]))

def main():
    cases=classifications()
    plan=load(ROOT/'PLAN.json')
    reports={}
    params={}
    panels={}
    for name,fixed_flag in archive_names():
        raw=load(ROOT/f'{name}.json.gz')
        rows=raw if fixed_flag else raw['rows']
        groups=collections.defaultdict(list)
        for r in rows:
            groups[r['condition'] if fixed_flag else r['panel']].append(r)
        reports[name]={group:aggregate(rs,cases[name],fixed_flag) for group,rs in groups.items()}
        if not fixed_flag:
            panels[name]=rows
            if 'train' in groups:
                for label,short in [('short_monitor',True),('prose_monitor',False)]:
                    traces=[row for row in groups['train'] if row['id'].startswith('monitor:stair:')==short]
                    reports[name][label]={'nll':-mean([x for row in traces for x in row['ref']]),
                                          'rows':len(traces)}
    paired_panels={}
    heldout=['HELDOUT-start','HELDOUT-A','HELDOUT-B']
    terminal=plan['evaluation_steps'][-1]
    for name,names in [('heldout',heldout),('regression',[f'start-{START}',f'A-{terminal}',f'B-{terminal}'])]:
        grouped=[[r for r in panels[n] if r['panel'] not in {'caption','train'}] for n in names]
        paired_panels[name]=dict(names=names,paired=paired(grouped))
    stages=[f'start-{START}']+[f'{a}-{s}' for s in plan['evaluation_steps'][1:] for a in ('A','B')]
    paired_panels['regression_all_stages']=dict(names=stages, paired=paired(
        [[r for r in panels[n] if r['panel'] not in {'caption','train'}] for n in stages]))
    # PR #132 A-985 17 captions, with PR #134's own 18 as a second baseline.
    cap17={k for k,v in load(BASE/'prose-depth/REVIEW.json')['A-985'].items()
           if v.get('caption')}
    assert len(cap17)==17,cap17
    cap18={k for k,v in cases[f'start-{START}'].items() if v.get('caption')}
    for name,rows in panels.items():
        caps={r['id'] for r in rows if r['panel']=='caption' and cases[name][r['id']]['caption']}
        if 'caption' in reports[name]:
            reports[name]['caption'].update(retained17=len(caps&cap17),retained18=len(caps&cap18),
                    new=sorted(caps-cap18),lost17=sorted(cap17-caps),lost18=sorted(cap18-caps))
    for arm in ('A','B'):
        ledger=[json.loads(t) for t in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        params[arm]=dict(updates=len(ledger),norm=mean([r['norm'] for r in ledger]),
            clip=sum(r['clip'] for r in ledger),path=sum(r['delta'] for r in ledger),
            seconds=sum(r['seconds'] for r in ledger),cpu=sum(r['cpu'] for r in ledger),
            nonpad=sum(r['nonpad'] for r in ledger),max_rss_KiB=max(r['rss_KiB'] for r in ledger),
            delta_by_stage={str(s):sum(r['delta'] for r in ledger if r['step']<=s) for s in plan['evaluation_steps'][1:]})
    ref_a={r['id']:r for r in panels['HELDOUT-A']}
    ref_b={r['id']:r for r in panels['HELDOUT-B']}
    family_deltas={}
    for k,a in sorted(ref_a.items()):
        b=ref_b[k]
        assert a['gold']==b['gold']
        family_deltas[k]=mean(a['ref'])-mean(b['ref'])
    paired_panels['family_nll_delta_B_minus_A']=family_deltas
    paired_panels['family_nll_B_improved']=sum(d<0 for d in family_deltas.values())
    paired_panels['family_nll_B_worsened']=sum(d>0 for d in family_deltas.values())
    save(ROOT/'RESULTS.json',dict(evaluation=reports,paired=paired_panels,optimizer=params))
    print(json.dumps(dict(heldout={n:reports[n] for n in heldout},paired=paired_panels,optimizer=params),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
