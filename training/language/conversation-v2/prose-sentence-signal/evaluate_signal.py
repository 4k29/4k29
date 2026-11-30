"""Evaluate conserved-weight models and the common-history controls."""
from train_signal import BASE,OLD,PARENT,ROOT,config,evaluate,load_state,ratio,torch
from weights import PIECES,canonical,load,save

@torch.inference_mode()
def probes(model, cases):
    result=[]
    for row in cases:
        q=model(torch.tensor([row['prefix']]))[0,-1].log_softmax(-1)
        p=q.exp()
        result.append(dict(id=row['id'],space=float(p[38]),lf=float(p[16]),eos=float(p[2]),
                           entropy=float(-(q*p).sum()),top=[[int(i),float(p[i])] for i in q.topk(10).indices]))
    return result

def get_model(folder):
    if folder is None:return ratio['start']()[0]
    return ratio['restore']('A',load_state(folder,git_only=True))[0]

@torch.inference_mode()
def diagnosis(model, rows, contexts):
    model.eval()
    refs=ratio['old']['gold_scores']
    details=[]
    for row in rows:
        p,g=row['prefix'],row['gold']
        lexical=canonical(row['text'],p+g)[0][len(p):]
        offset=row['second_offset']
        first=[i for i in range(offset) if lexical[i]]
        second=[i for i in range(offset,len(g)) if lexical[i]]
        starts={n:first[:n]+second[:n] for n in (1,4,8)}
        rest=first[8:]+second[8:]
        scores=[-v for v in refs(model,p,g)]
        sets={f'first{n}':sel for n,sel in starts.items()}
        sets.update(first_token=[0,offset],rest=rest,whole=first+second,whole_with_punctuation=list(range(len(g))))
        body_text=b''.join(PIECES[t] for t in g).decode()
        # Quoted introductory words are a diagnostic of surface form, not a success criterion.
        generic=tuple('この また その さらに しかし 一方 なお'.split())
        start_bytes=[0,sum(len(PIECES[t]) for t in g[:offset])]
        end_bytes=[]
        for k in start_bytes:
            suffix=body_text.encode()[k:].decode()
            end_bytes.append(k+next((len(word.encode()) for word in generic if suffix.startswith(word)),0))
        byte=0
        boilerplate=[]
        for i,t in enumerate(g):
            if any(a<=byte<b for a,b in zip(start_bytes,end_bytes,strict=True)):
                boilerplate.append(i)
            byte+=len(PIECES[t])
        sets['generic_prefix']=boilerplate
        sets['start_non_generic']=[i for i in starts[8] if i not in boilerplate]
        context=contexts[row['id']]
        horizon=min(257-len(context[k]) for k in ('correct','unrelated','short'))
        used=[i for i in starts[8] if i<horizon and i<offset]
        context_report={}
        for k in ('correct','unrelated','short'):
            path=context[k]
            ll=[-v for v in refs(model,path,g[:horizon])]
            context_report[k]=dict(length=len(path),nll=[ll[i] for i in used])
        details.append(dict(id=row['id'],positions=sets,nll=scores,context_positions=used,
            histories=context_report,unrelated_id=context['unrelated_id']))
    return details

@torch.inference_mode()
def short(model):
    rows=load(BASE/'prose-development/MONITOR.json')
    out=[]
    for row in rows:
        if not row['id'].startswith('monitor:stair:'):continue
        text=row['prefix']+row['gold']
        p,g=text[:4],text[4:]
        vals=ratio['old']['gold_scores'](model,p,g)
        out.append(dict(id=row['id'],gold=g,nll=[-x for x in vals]))
    return out

def main():
    config()
    paths={'start':None,'A-1959':OLD/'artifacts/B-1959','A':OLD/'artifacts/B-2935'}
    for arm in 'BC':
        paths.update({f'{arm}-1959':ROOT/'artifacts'/f'{arm}-1959',arm:ROOT/'artifacts'/f'{arm}-2935'})
    assert all((p/'checkpoint.json').is_file() for p in paths.values() if p)
    dev=load(ROOT/'DEV.json')
    contexts={r['id']:r for r in load(ROOT/'CONTEXTS.json')}
    histories=load(PARENT/'HISTORIES.json')
    for name,path in paths.items():
        model=get_model(path)
        model.eval()
        out=ROOT/f'DIAG-{name}.json'
        if not out.exists():
            data=dict(histories=probes(model,histories),short=short(model))
            if '-' not in name:data['opening']=diagnosis(model,dev,contexts)
            save(out,data)
        if '-' not in name and not (ROOT/f'heldout-{name}.json.gz').exists():
            evaluate(model,dev,f'heldout-{name}')
        if name=='A-1959' and not (ROOT/'A-1959-extra36.json.gz').exists():
            evaluate(model,load(PARENT/'DEV.json'),'A-1959-extra36')
        print(name,flush=True)

if __name__=='__main__':main()
