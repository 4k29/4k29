"""Freeze reviewed, source-attributed evaluation spans before training."""
from study import ROOT,PARENT,common,runner
from diagnose import prepare

def main():
    picks=(0,23,25,30,34,43,44,53,56,57,58,63,69,81,84,85,90,91,92,94,
           101,103,104,105,107,108,119,120,129,132,139,142,145,149,153,169,184,187,195)
    pool=common.read(ROOT/'SHORTLIST.json.gz')
    fresh=[pool[i] for i in picks]
    assert len({p['family'] for p in fresh})==len(fresh)
    legacy=[r for r in common.read(PARENT/'DEV.json') if r['panel']!='independent']
    common.save('DEV.json',legacy+fresh)
    common.save('EVAL_SELECTION.json',dict(indices=picks,sha=[r['sha'] for r in fresh],
        review='Human-authored passages inspected for complete prose, recognizable topic and two consecutive continuation sentences within 216 UTF-8 bytes. No model results used.'))
    common.save('DIAG-LEGACY.json',prepare([r for r in legacy if r['panel'] in ('fixed','extra')]))
    common.save('DIAG-INDEPENDENT.json',prepare(fresh))

if __name__=='__main__':
    main()
