"""Pin the matched curriculum and diagnostics before the first retained update."""
from run import *

# Review of the source prefix alone, before held-out inference.
REJECT={'連珠':'depends on an earlier ruleset', '一輪車':'historical excerpt omits its subject',
        '寄せ植え':'opening connector refers outside the paragraph', '煎餅':'opening contrast is missing',
        '扇子':'editorial extraction drops reading content', 'かるた':'same subject cluster as 花札',
        '高野豆腐':'same subject cluster as 豆腐', '甘納豆':'third reference sentence lists ingredients only',
        '火鉢':'subject depends on the section heading'}
def freeze():
    rows=load(ROOT/'DEV.json')
    rows=[r for r in rows if r['title'] not in REJECT]
    assert 24<=len(rows)<=40,len(rows)
    save(ROOT/'DEV.json',rows)
    dev=load(ROOT/'DEV_AUDIT.json')
    dev.update(manual_exclusions=REJECT,accepted=[r['id'] for r in rows])
    save(ROOT/'DEV_AUDIT.json',dev)
    files=['SCHEDULE.json.gz','POOLS.json.gz','CANDIDATES.json.gz','SOURCES.json.gz','SITES.json','AUDIT.json',
           'DEV.json','DEV_AUDIT.json','DEV_SOURCES.json','ANCESTRY.json','recovery.py','prepare.py','run.py','verify.py',
           'dev.py','acquire.py','../prose-ratio/artifacts/B-2935/checkpoint.json','../prose-ratio/LEDGER.jsonl',
           '../prose-ratio/SCHEDULE.json.gz','../prose-ratio/RIGHTS.json','../prose-development/TRAIN_INDEX.json',
           '../data/tokenizer.json','../../model.py']
    files.extend('../'+str(p.relative_to(BASE)) for p in REGULAR)
    count=load(ROOT/'AUDIT.json')['updates']
    save(ROOT/'PLAN.json',dict(inputs={f:sha(ROOT/f) for f in files},start=START,
        evaluation_steps=[START,START+round(count*.25),START+round(count*.5),START+count],
        targets=[200000,200000],perturbations=PERTURB,training_max_format_tokens=8,
        heldout_n=len(rows),heldout_probe_first_n=8,regression_probe_first_n=4,lr=3e-5,
        primary='new complete topical sentence and two connected new sentences, blinded fixed order, full vocabulary greedy, unedited',
        recovery='after padding, content must form a new natural sentence grounded in the prompt; first nonformat token is descriptive only',
        rng='inherit complete PR #134 state, CPU FP32, deterministic, two threads'))
    (ROOT/'PLAN.sha256').write_text(sha(ROOT/'PLAN.json')+'  PLAN.json\n')

if __name__=='__main__':freeze()
