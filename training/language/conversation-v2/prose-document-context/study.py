"""Run the inherited optimizer against source-aligned history and teacher masks."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent / 'prose-tokenizer'
sys.path.insert(0, str(PARENT))
import common
import run as runner

common.ROOT = runner.ROOT = ROOT
runner.SEED, runner.DROPOUT_SEED = 140801, 140802
legacy_batch = runner.batch
history = {}

def inputs(locked=True):
    if locked:
        for path,digest in common.read(ROOT/'PLAN.json')['sha256'].items():
            assert common.sha((ROOT/path).read_bytes()) == digest,path
    history.update({(i,o):(p,n) for i,o,p,n in common.read(ROOT/'CONTEXT.json.gz')})
    budget = common.read(PARENT/'BUDGET.json')
    budget['tokenizers'][1] = budget['tokenizers'][0]
    return budget, common.read(PARENT/'SCHEDULE.json.gz')

def batch(arm, item):
    if arm=='A':
        return legacy_batch('A',item)
    sequences, skips = [], []
    for ident,offset,_,tokens,_ in item['rows']:
        context = history.get((ident,offset))
        if context is None:
            sequences.append(tokens)
            skips.append(0)
            continue
        prefix,count = context
        assert prefix and count
        sequences.append(prefix+tokens[1:count+1])
        skips.append(len(prefix)-1)
        if count<len(tokens)-1:
            sequences.append(tokens)
            skips.append(count)
    x,y=runner.helpers['make_batch'](sequences)
    for index,skip in enumerate(skips):
        y[index,:skip]=-100
    return x,y

legacy_tokenizer=runner.tokenizer
runner.tokenizer=lambda arm: legacy_tokenizer('A')
runner.inputs,runner.batch=inputs,batch

def verify_schedule():
    budget,schedule=inputs(False)
    for item in schedule:
        _,y=legacy_batch('A',item)
        xb,yb=batch('B',item)
        assert xb.shape[1]<=256
        assert runner.torch.equal(y[y!=-100],yb[yb!=-100])
    assert sum(b['bytes'] for b in schedule)==budget['bytes']==6666084
    print('All original target positions, order and loss denominators match.')

if __name__=='__main__':
    command=sys.argv[1]
    if command=='verify':
        verify_schedule()
    elif command=='train':
        runner.train('B')
    elif command=='witness':
        runner.witness('B')
