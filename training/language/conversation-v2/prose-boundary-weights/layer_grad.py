"""Measure per-block gradients on identical archived states without updating them."""
import collections
import math
from evaluate import model_at
from train_weights import BASE,OLD,ROOT,F,config,ratio,torch,weight
from weights import save

def gradients(model,item,block):
    x,y=ratio['make_batch'](item['rows'])
    n=item['targets']
    model.eval()
    initial_rng=torch.get_rng_state().clone()
    named=list(model.named_parameters())
    params=[p for _,p in named]
    terms=F.cross_entropy(model(x).flatten(0,1),y.flatten(),ignore_index=-100,reduction='none').reshape_as(y)
    choose=lambda indexes:terms[tuple(zip(*indexes))]
    objectives={'mean':terms.sum()/n,'donor':choose(block['donor']).mean(),
                'dest_body':choose(block['B']).mean(),'dest_sentence':choose(block['C']).mean(),
                'weighted_B':(weight(x,y,block,'B')*terms).sum()/n,
                'weighted_C':(weight(x,y,block,'C')*terms).sum()/n}
    vectors={k:torch.autograd.grad(z,params,retain_graph=i+1<len(objectives))
             for i,(k,z) in enumerate(objectives.items())}
    assert all(p.grad is None for p in params)
    assert torch.equal(initial_rng,torch.get_rng_state())
    groups=collections.defaultdict(list)
    groups['all']=list(range(len(params)))
    for i,(key,_) in enumerate(named):
        prefix=key.split('.')
        name='.'.join(prefix[:2]) if prefix[0]=='blocks' else prefix[0]
        groups[name].append(i)
    out={}
    for group,indexes in groups.items():
        dots=lambda a,b: math.fsum(float((vectors[a][i]*vectors[b][i]).sum()) for i in indexes)
        norms={tag:math.sqrt(dots(tag,tag)) for tag in vectors}
        pair={}
        for a,b in (('mean','weighted_B'),('mean','weighted_C'),('donor','dest_body'),('donor','dest_sentence')):
            prod=dots(a,b)
            denom=norms[a]*norms[b]
            pair[a+':'+b]=dict(inner=prod,cosine=prod/denom if denom else None)
        out[group]=dict(norms=norms,pairs=pair)
    return out

def main():
    _,schedule,blocks=config()
    first=min(map(int,blocks))
    item=schedule[first-986]
    block=blocks[str(first)]
    paths={'start':None,'A-1959':OLD/'artifacts/B-1959','A-2935':OLD/'artifacts/B-2935'}
    paths.update({f'{arm}-{point}':ROOT/'artifacts'/f'{arm}-{point}' for arm in 'BC' for point in (1959,2935)})
    full={}
    for k,path in paths.items():
        full[k]=gradients(model_at(path),item,block)
    save(ROOT/'LAYER_GRAD.json',dict(batch_step=first,dropout=False,discarded_optimizer_calls=0,result=full))

if __name__=='__main__':main()
