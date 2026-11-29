"""Compare terminal parameter differences without touching optimizer states."""
import collections
import itertools
import math
from evaluate import ROOT,OLD,model_at
from weights import save

if __name__=='__main__':
    paths=dict(A=OLD/'artifacts/B-2935',B=ROOT/'artifacts/B-2935',C=ROOT/'artifacts/C-2935')
    params={k:{n:p.detach() for n,p in model_at(folder).named_parameters()} for k,folder in paths.items()}
    pairs={}
    for a,b in itertools.combinations(params,2):
        l2=collections.Counter()
        assert params[a].keys()==params[b].keys()
        for name,x in params[a].items():
            s=float((x.double()-params[b][name].double()).square().sum())
            group='.'.join(name.split('.')[:2]) if name.startswith('blocks.') else name.split('.')[0]
            l2[group]+=s
        pairs[f'{a}:{b}']=dict(total=math.sqrt(math.fsum(l2.values())),layers={k:math.sqrt(v) for k,v in l2.items()})
    save(ROOT/'STATE_DISTANCE.json',pairs)
