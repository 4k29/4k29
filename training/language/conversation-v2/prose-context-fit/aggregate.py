"""Derive paired ranking, greedy, and short-text curves from archived traces."""
import collections
import statistics
from assess import *

def avg(x):
    return statistics.fmean(x) if x else None

def contrast(rows,n=None):
    pairs=[]
    for r in rows:
        s=[avg(seq[:n]) for seq in r['logps']]
        ref=-(s[0]+s[3])/2
        neg=-(s[1]+s[2])/2
        first=s[0]>s[1]
        second=s[3]>s[2]
        conditional=[s[0]-s[2],s[3]-s[1]]
        free=[avg(seq[:n]) for seq in r['unconditional']]
        pairs.append(dict(id=r['id'],positive_nll=ref,negative_nll=neg,
            gap=neg-ref,correct=int(first)+int(second),both=int(first and second),
            correct_same_target=sum(v>0 for v in conditional),
            gaps_same_target=conditional,bos_correct=int(free[0]>free[1])+int(free[3]>free[2]),
            bos_both=int(free[0]>free[1] and free[3]>free[2]),
            bos_agreement=int(first==(free[0]>free[1]))+int(second==(free[3]>free[2])),
            rank=avg([math.log1p(math.exp(s[1]-s[0])),math.log1p(math.exp(s[2]-s[3]))])))
    means={k:avg([p[k] for p in pairs]) for k in ['positive_nll','negative_nll','gap','rank']}
    counts={k:sum(p[k] for p in pairs) for k in ['correct','both','correct_same_target','bos_correct','bos_both','bos_agreement']}
    return dict(pairs=len(pairs),**means,**counts,contexts=avg([x for p in pairs for x in p['gaps_same_target']]),cases=pairs)

def group(rows,labels,fixed=False):
    out=collections.Counter()
    ids=collections.Counter()
    ref=[]
    exits=[]
    starts=[]
    recurrence=[]
    for r in rows:
        key=r['id']+(':'+r['condition'] if fixed else '')
        z=labels.get(key,{})
        for field in ('one','two','topic','caption','harmful','drift','proper_end'):
            out[field]+=int(z.get(field,False))
        if set(r['generated'])&{16,38} and not set(r['generated'])-{16,38,2}:
            out['format_only']+=1
        out['EOS']+=r['stop']=='EOS'
        ids.update(r['generated'])
        ref.extend(-nll for nll in r.get('ref',r.get('logp',[])))
        if not fixed and r.get('first') is not None:
            starts.append(r['first'])
        if fixed and r['first_nonformat'] is not None:
            k=r['first_nonformat']
            exits.append(k)
            recurrence.append(ratio['old']['repeated_gram'](r['generated'][k:]) is not None)
    denom=sum(ids.values())
    return dict(n=len(rows),counts=dict(out),nll=avg(ref),lf=ids[16]/denom,
        space=ids[38]/denom,digit=sum(ids[i] for i in range(54,64))/denom,
        first_lf=avg([r['steps'][0]['lf'] for r in rows]),
        first_space=avg([r['steps'][0]['space'] for r in rows]),
        exit_count=len(exits),exit_position=avg(exits),repeat_after_exit=sum(recurrence),
        avg_first_divergence=avg(starts),first_divergence_count=len(starts))

def paired(archives):
    groups=[]
    common=None
    for rows in archives:
        rmap={r['id']:r for r in rows}
        groups.append(rmap)
        here={(r['id'],j) for r in rows for j,p in enumerate(r['steps'])
              if p['ref'] is not None and r['generated'][j]!=2}
        common=here if common is None else common&here
    idx=sorted(common)
    keys={(r['id'],j) for r in archives[0] for j in range(len(r['ref']))}
    excluded=keys-common
    due_to_eos=sum(any(g[case]['stop']=='EOS' and j>=len(g[case]['generated'])-1
                       for g in groups) for case,j in excluded)
    results=[]
    for g in groups:
        teacher=-avg([g[i]['ref'][j] for i,j in idx])
        self=-avg([g[i]['steps'][j]['ref'] for i,j in idx])
        results.append(dict(teacher=teacher,self=self,gap=self-teacher,positions=len(idx),
                            all_positions=len(keys), excluded_eos=due_to_eos, excluded_budget=len(excluded)-due_to_eos))
    return results

def main():
    ratings=judgments()
    stats={}
    data={}
    fit={}
    for name,fixed,r in traces():
        label='FIXED-'+name if fixed else name
        panel=r['condition'] if fixed else ('short_monitor' if r['panel']=='train' and r['id'].startswith('monitor:stair:')
               else 'prose_monitor' if r['panel']=='train' else r['panel'])
        data.setdefault(label,{}).setdefault(panel,[]).append(r)
    cap17={k for k,v in load(BASE/'prose-depth/REVIEW.json')['A-985'].items() if v['caption']}
    cap18={k for k,v in ratings['start-2935'].items() if v['caption']}
    assert len(cap17)==17 and len(cap18)==18
    for name,d in data.items():
        stats[name]={panel:group(rs,ratings.get(name,{}),name.startswith('FIXED-')) for panel,rs in d.items()}
        if 'caption'in d:
            got={r['id'] for r in d['caption'] if ratings[name][r['id']]['caption']}
            stats[name]['caption'].update(keep17=len(got&cap17),keep18=len(got&cap18),
                 new=sorted(got-cap18),lost=sorted(cap18-got))
        if not name.startswith('FIXED-'):
            path=ROOT/f'FIT-{name}.json'
            if path.exists():
                rows=load(path)
                fit[name]={str(n):contrast(rows,n) for n in (1,4,8,None)}
    heldout=[f'HELDOUT-{a}' for a in ('start','A','B','C')]
    histories=paired([data[n]['context-fit-holdout'] for n in heldout])
    pairs={name:data[name]['context-fit-holdout'] for name in heldout}
    comparisons={}
    for a,b in zip(heldout,heldout[1:]):
        rows=list(zip(pairs[a],pairs[b],strict=True))
        assert all(left['id']==right['id'] for left,right in rows)
        comparisons[f'{a}:{b}']=dict(
            identical_tokens=sum(left['generated']==right['generated'] for left,right in rows),
            lower_reference_nll=sum(avg(right['ref'])>avg(left['ref']) for left,right in rows),
            higher_reference_nll=sum(avg(right['ref'])<avg(left['ref']) for left,right in rows))
    legacy_histories={}
    for step in STAGES[1:]:
        rows=[data[name]['fixed']+data[name]['extra'] for name in
              ['start-2935']+[f'{arm}-{step}' for arm in 'ABC']]
        legacy_histories[str(step)]=paired(rows)
    forwards={}
    for name,panels in data.items():
        if name.startswith('HELDOUT-') or name in new_names() or name in {'FIXED-'+n for n in new_names()}:
            raw=[row for rows in panels.values() for row in rows]
            if name.startswith('FIXED-'):
                forwards[name]=sum(len(r['generated'])+bool(r['gold'])+bool(r['gold'] and r['added']) for r in raw)
            else:
                forwards[name]=sum(len(r['generated'])+2*bool(r['gold']) for r in raw)
    for name in fit:
        forwards['FIT-'+name]=2*fit[name]['None']['pairs']
    optimization={}
    for arm in 'ABC':
        p=PARENT if arm=='A' else ROOT
        ledger=[json.loads(x) for x in (p/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        aux=[r['aux'] for r in ledger if r.get('aux')]
        optimization[arm]=dict(main=sum(r['targets'] for r in ledger),updates=len(ledger),aux_calls=len(aux),
             positive=sum(x['positive_tokens'] for x in aux),negative=sum(x['negative_scored_tokens'] for x in aux),
             forwards=sum(r.get('forwards',1) for r in ledger),clipped=sum(r['clip'] for r in ledger),
             norm=avg([r['norm'] for r in ledger]),path=sum(r['delta'] for r in ledger),
             seconds=sum(r['seconds'] for r in ledger),cpu=sum(r['cpu'] for r in ledger))
    save(ROOT/'RESULTS.json',dict(greedy=stats,fit=fit,histories=histories,comparisons=comparisons,legacy_histories=legacy_histories,evaluation_forwards=forwards,optimization=optimization))
    print(json.dumps(dict(terminal={k:{'greedy':stats[k],'fit':{i:v for i,v in fit[k]['None'].items() if i!='cases'}}
      for k in heldout},histories=histories,optimization=optimization),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
