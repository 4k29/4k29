"""Use the inherited architecture, optimizer, masks, and greedy evaluator."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'prose-tokenizer'
sys.path.insert(0,str(OLD))
import common
import run as runner

common.ROOT=runner.ROOT=ROOT
runner.SEED,runner.DROPOUT_SEED=140801,140802
legacy=runner.tokenizer
runner.tokenizer=lambda arm:legacy('A')
ordinary=runner.batch
runner.batch=lambda arm,item:ordinary('A',item)

def inputs(arm,locked=True):
    if locked:
        for p,digest in common.read(ROOT/'PLAN.json')['sha256'].items():
            assert common.sha((ROOT/p).read_bytes())==digest,p
    return common.read(ROOT/'BUDGET.json'),common.read(ROOT/f'SCHEDULE-{arm}.json.gz')

def main():
    command,arm=sys.argv[1:3]
    runner.inputs=lambda:inputs(arm)
    if command=='train':
        runner.train(arm)
    elif command=='witness':
        runner.witness(arm)
    elif command=='final':
        k=inputs(arm)[0]['updates']
        model,_=runner.restore(arm,runner.git_state(arm,k))
        runner.evaluate(model,arm,k,independent=True)

if __name__=='__main__':
    main()
