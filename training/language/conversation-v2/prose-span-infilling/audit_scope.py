"""Count selection coverage and preserve explicit reasons for eligible rejections."""
from collections import Counter, defaultdict
from study import common, inputs, runner, spans

def main():
    _,schedule,selected=inputs()
    _,pieces,_=runner.tokenizer('A')
    totals=defaultdict(Counter)
    length=Counter()
    kept_docs=set()
    for k,(batch,sel) in enumerate(zip(schedule,selected,strict=True)):
        source=batch['source']
        key=f'{k//454}:{source}'
        counts=totals[key]
        by_row=defaultdict(list)
        for r,i,j,l,h in sel:
            by_row[r].append((i,j,l,h))
            length[j-i]+=1
        for r,(doc,offset,size,ids) in enumerate(batch['rows']):
            budget=len(ids)-1
            accepted=by_row[r]
            counts.update(teachers=budget,bytes=size,windows=1,retained_spans=len(accepted),
                          retained_teachers=sum(j-i for i,j,_,_ in accepted))
            if source=='stair':
                counts['caption_protected']+=1
                assert not accepted
                continue
            eligible={tuple(p) for p,_ in spans(ids,pieces,fragment_start=offset!=0)}
            assert set(accepted)<=eligible
            counts['windows_with_no_eligible_span']+=int(not eligible)
            counts['eligible_candidates']+=len(eligible)
            if accepted:
                kept_docs.add(doc)
            for i,j,l,h in eligible-set(accepted):
                reason='overlap_with_kept' if any(i<b and a<j for a,b,_,_ in accepted) else 'budget_or_deterministic_priority'
                counts[reason]+=1
    common.save('COVERAGE.json',dict(intervals=totals,length_distribution=dict(sorted(length.items())),
                                      docs=len(kept_docs),spans=sum(length.values())))
    print(len(kept_docs),sum(length.values()))

if __name__=='__main__':
    main()
