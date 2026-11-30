"""Reuse an existing case judgment when both prompt ID and token sequence match."""
from review import ROOT,OLD,PARENT,load,save,rows

def inherited(name):
    step=name.split('-')[1]
    a=load(OLD/'REVIEW.json')
    b=load(PARENT/'REVIEW.json')
    ratings=a['B-'+step] | b.get('A-'+step,{})
    if step=='2935':ratings.update(a['holdout-B'] | b['heldout-A'])
    return ratings

def matched(destination,reference,reviews):
    labels=inherited(reference) if reference.startswith('A-') else reviews.get(reference,{})
    known={r['id']:r for r in rows(reference)}
    all_cases={}
    for r in rows(destination):
        k=r['id']
        q=known.get(k)
        if q and k in labels and q['gold']==r['gold'] and q['generated']==r['generated']:
            all_cases[k]=dict(labels[k],same_trace_as=reference)
    return all_cases

def add(destination,references):
    p=ROOT/'REVIEW.json'
    reviews=load(p) if p.exists() else {}
    out=reviews.setdefault(destination,{})
    for r in references:
        for k,v in matched(destination,r,reviews).items():out.setdefault(k,v)
    save(p,reviews)
    return out
