"""Score common reference tokens under fixed prior-sentence interventions."""
import sys

from setup_study import ROOT, common, runner, inputs

# Follow the fixed evaluation panel order to break ties. Manuscript groupings
# describe topic, independently of relation and model scores.
TOPICS=(
    (67,73,121,45,52,77,128,211,38,64,118,146,148,194,196,72,123,151,152,207),
    (163,198,97,102,188,156,175,204,209),
    (136,131,133,134,154,143,76,61,93),
)
# Keep like domains separate for the same-domain replacement where possible.
SPECIALIZED=(
    {136,146,148,143,151,152,154},
    {121,128,131,133,134,123,118},
    {163,188,156,175,204,209,38},
    {198,97,102},
    {73,194,196,52,45,77,211,64,76,72,207},
)

def groups(index):
    for g in SPECIALIZED:
        if index in g:
            return g
    return next(g for g in TOPICS if index in g)

def cases():
    enc,_,_=runner.tokenizer('A')
    dev=[r for r in common.read(ROOT/'DEV.json') if r['panel']=='independent']
    out=[]
    for row in dev:
        ix=row['shortlist_index']
        same=groups(ix)
        prefix=row['prefix']
        n=len(enc(prefix))
        def closest(candidates):
            return min(candidates,key=lambda r:(abs(len(enc(r['prefix']))-n),r['shortlist_index']))
        matched=closest(r for r in dev if r['shortlist_index']!=ix and r['shortlist_index'] in same)
        other=closest(r for r in dev if r['shortlist_index'] not in same)
        second,third=row['gold'].split('。',1)
        second+='。'
        y=enc(third)
        assert y and len(y)<=256
        x={name:[1]+enc(text) for name,text in (
            ('normal',prefix+second),('short',second),('other',other['prefix']+second),
            ('same_domain',matched['prefix']+second))}
        assert all(len(p)+len(y)<=257 for p in x.values())
        out.append(dict(id=row['id'],relation=row['relation'],reference=y,bytes=len(third.encode()),
                   x=x,other=other['id'],same_domain=matched['id']))
    return out

@runner.torch.inference_mode()
def score_state(arm,k,new):
    runner.inputs=lambda:inputs(arm)
    if k:
        model,_=runner.restore(arm,runner.git_state(arm,k))
    else:
        model,_=runner.setup()
    model.eval()
    if new:
        data=cases()
    else:
        prior=common.read(ROOT.parent/'prose-document-context/DIAG-INDEPENDENT.json')
        data=[dict(id=r['id'],reference=r['gold'],bytes=len(bytes.fromhex(r['gold_bytes'])),
               x={key:r[key] if key!='normal' else r['prefix'] for key in ('normal','short','other')}) for r in prior]
    rows=[]
    for r in data:
        y=r['reference']
        rows.append(dict(**r,scores={name:runner.score(model,p,y) for name,p in r['x'].items()},
                    positions={name:len(p)-1 for name,p in r['x'].items()},
                    shared_types={name:len(set(p)&set(y)) for name,p in r['x'].items()}))
    common.save(f'DIAG-{arm}-{k}'+('-independent' if new else '')+'.json.gz',rows)

if __name__=='__main__':
    for arm in 'AB':
        budget,_=inputs(arm)
        for k in (0,*budget['points'][2:]):
            score_state(arm,k,False)
        score_state(arm,budget['updates'],True)
