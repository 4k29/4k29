"""Freeze manually reviewed data and one matched auxiliary schedule."""
import random
import subprocess
from materials import *

def stats(pair):
    a,b=pair['left'],pair['right']
    ta,tb=set(a['gold']),set(b['gold'])
    return dict(prefix_tokens=[len(a['prefix']),len(b['prefix'])],target_tokens=[len(a['gold']),len(b['gold'])],
        overlap=len(ta&tb)/len(ta|tb),
        punctuation=[[row['y'].count(q) for q in '、。,：'] for row in (a,b)],
        numbers=[bool(re.search(r'[0-9０-９]',r['y'])) for r in (a,b)])
def main():
    reviewed=load(ROOT/'selection.json')
    proposals=load(ROOT/'TRAIN_PROPOSALS.json')
    chosen=[]
    for k,v in reviewed['train'].items():
        p=proposals[int(k)]
        chosen.append(dict(**p,positive='同じ原文の連続する完全な二文',cross_rejection=v,match=stats(p)))
    families=[p[s]['family'] for p in chosen for s in ('left','right')]
    assert len(families)==len(set(families))
    pool=load(ROOT/'HELDOUT_POOL.json')
    titles=load(ROOT/'PAIR_TITLES.json')
    crossed=[]
    for k,(i,j,reason) in reviewed['cross'].items():
        a,b=titles[int(k)]
        p=dict(id='test-fit:'+k,left=pool[a][i],right=pool[b][j])
        crossed.append(dict(**p,positive='同じ固定版の連続する二文',cross_rejection=reason,match=stats(p)))
    cross_names={p[s]['title'] for p in crossed for s in ('left','right')}
    free=[pool[k][i]['free'] for k,i in reviewed['free'].items()]
    assert not (cross_names & reviewed['free'].keys())
    dump(ROOT/'TRAIN_PAIRS.json',chosen)
    dump(ROOT/'CROSSED.json',crossed)
    dump(ROOT/'FREE.json',free)
    dump(ROOT/'PAIR_AUDIT.json',dict(train_accepted=len(chosen),crossed_accepted=len(crossed),free=len(free),
        train_other_proposals='同分野の対応、二方向の不適合、family非重複のすべてを確認できない候補は未採用',
        train_rejected_ids=[r['id'] for r in proposals if str(r['id']) not in reviewed['train']],
        crossed_excluded=[i for i in range(len(titles)) if str(i) not in reviewed['cross']]))
    rng=random.Random(1382026)
    order=[]
    for _ in range(2):
        permutation=chosen.copy()
        rng.shuffle(permutation)
        order+=permutation
    steps=[2936+int((i+.5)*385/len(order)) for i in range(len(order))]
    steps[min(range(len(steps)),key=lambda i:abs(steps[i]-3128))]=3128
    assert len(set(steps))==len(order)
    dump(ROOT/'AUX.json',{str(step):p for step,p in zip(steps,order,strict=True)})
    dump(ROOT/'MONITOR.json',chosen[::3])
    files=['selection.json','TRAIN_PAIRS.json','FREE.json','CROSSED.json','PAIR_AUDIT.json',
           'fit.py','AUX.json','MONITOR.json','HELDOUT_AUDIT.json','ANCESTRY.json',
           '../prose-recovery/PLAN.json','../prose-recovery/SCHEDULE.json.gz','../prose-recovery/run.py',
           '../prose-recovery/A-LEDGER.jsonl','../prose-recovery/artifacts/A-3320/checkpoint.json',
           '../prose-recovery/artifacts/B-3320/checkpoint.json','../prose-ratio/artifacts/B-2935/checkpoint.json',
           '../data/tokenizer.json','../../model.py']
    dump(ROOT/'PLAN.json',dict(files={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
        source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        stages=[2935,3031,3127,3320],main_targets=400000,optimizer_updates=385,lr=3e-5,
        pos=.1,rank=.1,auxiliary_calls=len(order),pair_exposure=2,free=len(free),cross_pairs=len(crossed),
        rubric='Full-vocabulary greedy without adjustments. New topical complete one sentence, two mutually coherent complete new sentences, topic, harmonic repetition, drift, EOS. Judge held-out pooled with model name hidden.'))
    (ROOT/'PLAN.sha256').write_text(hashlib.sha256((ROOT/'PLAN.json').read_bytes()).hexdigest()+'  PLAN.json\n')

if __name__=='__main__':main()
