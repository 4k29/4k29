"""Register the complete experiment before first retained update."""
import statistics
from run import *

def main():
    budget,schedule=inputs(False)
    assert budget['A_teachers']>=2_000_000 and len(schedule)==budget['updates']
    dev=read(ROOT/'DEV.json')
    assert len([r for r in dev if r['panel']=='independent'])==32
    encoders=[tokenizer(a)[0] for a in 'AB']
    shortening=read(ROOT/'EVAL_CROPS.json') if (ROOT/'EVAL_CROPS.json').exists() else {}
    for row in dev:
        prefix,gold=(raw_case(row,k) for k in ('prefix','gold'))
        if max(sum(map(len,boundary(enc,prefix,gold)[:2])) for enc in encoders)<=257:
            continue
        assert row['panel']!='independent'
        current=row['gold']
        while max(sum(map(len,boundary(enc,prefix,row['gold'].encode())[:2])) for enc in encoders)>257:
            row['gold']=row['gold'][:-1]
        shortening[row['id']]=dict(previous_bytes=len(current.encode()), common_bytes=len(row['gold'].encode()))
    save('DEV.json',dev)
    save('EVAL_CROPS.json',shortening)
    validates={}
    for arm in 'AB':
        enc,pieces,digest=tokenizer(arm)
        cases={}
        for row in dev:
            raw=[raw_case(row,k) for k in ('prefix','gold')]
            x,y,forced=boundary(enc,*raw)
            assert [b''.join(pieces[t] for t in ids) for ids in (x,y)]==raw
            assert len(x)+len(y)<=257,row['id']
            cases[row['id']]=dict(context=len(x),target=len(y),forced=forced)
        validates[arm]=cases
    save('EVAL_ALIGNMENT.json',validates)
    paths=['common.py','lexical.py','freeze.py','prepare_evaluation.py','run.py','preflight.py','acquire.py','lock.py',
           'DATA_AUDIT.json','HISTORICAL_AUDIT.json','DEV_AUDIT.json','BUDGET.json','BENCHMARK.json','EVAL_ALIGNMENT.json','EVAL_CROPS.json',
           'VOCAB_INDEX.json','TOKENIZER_AUDIT.json','TOKENIZER-B.json','SEGMENTS.json.gz','TRAIN.json.gz','DEV.json',
           'SCHEDULE.json.gz','ACQUIRED.json','ANCESTRY.json','../../model.py','../new_tokenizer.py',
           '../eval_core.py','../prose-depth/train.py','../data/tokenizer.json','../prose-context-fit/CROSSED.json',
           '../modern-corpus/next-foundation/WORD_BOUNDARY_DIAGNOSIS_PLAN.json']
    save('PLAN.json',dict(sha256={p:sha((ROOT/p).read_bytes()) for p in paths},config=CONFIG,
        seed=SEED,dropout_seed=DROPOUT_SEED, budget=budget,
        primary='Independent32 terminal common-byte lossless greedy; single- and two-sentence meaning',
        tokenizer_comparison='A current BPE3997; B train-only Japanese lexicon of the same vocabulary size',
        stops='Whole greedy token retained at byte threshold; no right cropping or repair; cap160 tokens and context256.',
        weighting='Fixed byte order; each update active token CE divided by tokenizer-specific active count',
        evaluation='Byte matched forced boundary if necessary, EOS excluded from BPB; stable blind judgments; no sealed test',
        operations='Two CPU threads, frozen byte-matched LR; midpoint and terminal full Git serialized-state archives'))

if __name__=='__main__':main()
