"""Reuse existing judgments only for identical prompts and greedy continuations."""
import sys
from review import ROOT,OLD,load,rows,save

def apply(name,reference=None):
    path=ROOT/'REVIEW.json'
    review=load(path) if path.exists() else {}
    ratings=load(OLD/'REVIEW.json')
    if reference is None:
        step=name.split('-')[1]
        reference='A-'+step
        previous=ratings['B-'+step]
        if step=='2935':previous=previous | ratings['holdout-B']
    else:
        previous=review[reference]
    known={r['id']:r for r in rows(reference)}
    target=review.setdefault(name,{})
    for r in rows(name):
        identifier=r['id']
        if identifier not in previous:continue
        q=known.get(identifier)
        if q and q['generated']==r['generated'] and q['gold']==r['gold']:
            target[identifier]=dict(previous[identifier],source_identical_trace=reference)
    save(path,review)
    return len(target)

if __name__=='__main__':print(apply(*sys.argv[1:]))
