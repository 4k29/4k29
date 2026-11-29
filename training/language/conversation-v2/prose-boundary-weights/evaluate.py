"""Evaluate archived states after freezing both terminal checkpoints."""
import gzip
import json
from train_weights import ROOT,BASE,OLD,ratio,torch,config,load_state,old_evaluate
from weights import load,save,PIECES,WS

def write_evaluation(model,cases,label):
    # The inherited evaluator is wrapped by torch.inference_mode; an absolute
    # label keeps the output in the child study without changing the evaluator.
    old_evaluate(model,cases,str(ROOT/label))


@torch.inference_mode()
def probes(model, rows):
    model.eval()
    body=[i for i,x in enumerate(PIECES) if i>=6 and any(c.isalnum() for c in x.decode(errors='replace'))]
    result=[]
    for row in rows:
        q=model(torch.tensor([row['prefix']]))[0,-1].log_softmax(-1)
        p=q.exp()
        k=q.topk(10).indices.tolist()
        result.append(dict(id=row['id'],ASCII=float(p[38]),lf=float(p[16]),whitespace=float(p[sorted(WS)].sum()),
            eos=float(p[2]),body=float(p[body].sum()),remaining=float(1-p[sorted(WS)].sum()-p[2]-p[body].sum()),
            entropy=float(-(q*p).sum()),top=[[i,float(p[i])] for i in k]))
    return result

@torch.inference_mode()
def monitor(model):
    model.eval()
    result=[]
    for row in load(BASE/'prose-development/MONITOR.json'):
        if not row['id'].startswith('monitor:stair:'):continue
        text=row['prefix']+row['gold']
        prefix,gold=text[:4],text[4:]
        result.append(dict(id=row['id'],prefix=prefix,gold=gold,nll=[-x for x in ratio['old']['gold_scores'](model,prefix,gold)]))
    return result

@torch.inference_mode()
def boundary(model,cases):
    model.eval()
    out={}
    for row in cases:
        p,g=row['prefix'],row['gold']
        q=model(torch.tensor([(p+g)[:-1]]))[0,len(p)-1:].softmax(-1)
        out[row['id']]=dict(lf=q[:,16].tolist(),space=q[:,38].tolist(),eos=q[:,2].tolist())
    return out

def model_at(path):
    if path is None:return ratio['start']()[0]
    return ratio['restore']('A',load_state(path,git_only=True))[0]

def main():
    config()
    independent=load(ROOT/'DEV.json')
    histories=load(ROOT/'HISTORIES.json')
    models={'start':None,'A-1959':OLD/'artifacts/B-1959','A':OLD/'artifacts/B-2935',
            'B-1959':ROOT/'artifacts/B-1959','B':ROOT/'artifacts/B-2935',
            'C-1959':ROOT/'artifacts/C-1959','C':ROOT/'artifacts/C-2935'}
    assert all((p/'checkpoint.json').is_file() for p in models.values() if p)
    old_cases=[r for r in load(OLD/'DEV.json') if r['panel']=='ratio-heldout']
    for label,path in models.items():
        model=model_at(path)
        dest=ROOT/f'probes-{label}.json'
        if not dest.exists():
            save(dest,dict(histories=probes(model,histories),short=monitor(model)))

        if '-' not in label:
            binary=ROOT/f'heldout-{label}.json.gz'
            if not binary.exists():write_evaluation(model,independent,f'heldout-{label}')
            result=load(binary)
            if 'reference_boundary' not in result:
                result['reference_boundary']=boundary(model,independent)
                tmp=binary.with_suffix('.tmp')
                tmp.write_bytes(gzip.compress(json.dumps(result,ensure_ascii=False,allow_nan=False).encode(),mtime=0))
                tmp.replace(binary)
        print('evaluated',label,flush=True)
    if (ROOT/'rolling'/'supplemental-running').exists():return
    snapshot=ROOT/'rolling'/'1471'
    if (snapshot/'rolling.pt').exists() and not (ROOT/'A-1471-extra.json.gz').exists():
        state=load_state(snapshot)
        assert state['cursor']==1471
        model,_=ratio['restore']('A',state)
        write_evaluation(model,old_cases,'A-1471-extra')
        save(ROOT/'probes-A-1471.json',dict(histories=probes(model,histories),short=monitor(model)))
    if not (ROOT/'A-1959-extra.json.gz').exists():
        write_evaluation(model_at(models['A-1959']),old_cases,'A-1959-extra')


if __name__=='__main__':main()
