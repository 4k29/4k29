"""Reproduce PR 139/140 with the sole training change of initialization and dropout seeds."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AB = ROOT.parent / 'prose-tokenizer'
C = ROOT.parent / 'prose-tokenizer-matched'
sys.path.insert(0, str(AB))
import common
import run as runner
from new_tokenizer import WORD

legacy_tokenizer = common.tokenizer
common.ROOT = runner.ROOT = ROOT
runner.SEED = 140801
runner.DROPOUT_SEED = 140802

def parent(arm):
    return C if arm == 'C' else AB

def tokenizer(arm):
    folder = parent(arm)
    if arm == 'A':
        return legacy_tokenizer(arm)
    path = folder / f'TOKENIZER-{arm}.json'
    raw = path.read_bytes()
    spec = json.loads(raw)
    pieces = list(map(bytes.fromhex, spec['bytes']))
    if arm == 'B':
        enc = common.LexicalEncoder(spec)
    else:
        rules = spec['merges']
        def enc(text):
            return WORD.apply_rules([6+n for n in text.encode()], rules)
    return enc, pieces, common.sha(raw)

def batch(arm,item):
    seqs=[row[3 if arm=='A' else 4] for row in item['rows']]
    if arm=='C':
        seqs=[seq[i:i+257] for seq in seqs for i in range(0,len(seq)-1,256)]
    return runner.helpers['make_batch'](seqs)

runner.tokenizer = tokenizer
runner.batch = batch

def inputs(arm):
    plan = common.read(ROOT/'PLAN.json')
    for path,digest in plan['sha256'].items():
        assert common.sha((ROOT/path).read_bytes()) == digest,path
    budget = common.read(parent(arm)/'BUDGET.json')
    if arm=='C':
        # Runner uses index zero for non-B arms.
        budget['tokenizers'][0]=budget['tokenizers'][1]
    return budget, common.read(parent(arm)/'SCHEDULE.json.gz')

def configure(arm):
    assert arm in ('A','B','C')
    runner.inputs=lambda:inputs(arm)

def evaluate_end(arm):
    budget,_=inputs(arm)
    end=budget['updates']
    model,_=runner.restore(arm,runner.git_state(arm,end))
    runner.evaluate(model,arm,end,independent=True)

def preflight():
    for arm in 'ABC':
        budget,schedule=inputs(arm)
        enc,pieces,digest=tokenizer(arm)
        assert len(pieces)==3997 and pieces[6:262]==[bytes((i,)) for i in range(256)]
        assert digest==budget['tokenizers'][arm=='B']
        raw='日本語、未知𠮷🧪\n　・'.encode()
        assert b''.join(pieces[t] for t in enc(raw.decode()))==raw
        assert sum(b['bytes'] for b in schedule)==6666084
        assert len(schedule)==1794
        model,_=runner.setup()
        assert sum(p.numel() for p in model.parameters())==11225280
    print('Seed, complete vocabulary, fixed schedules and model configuration validated')

if __name__=='__main__':
    job=sys.argv[1]
    if job=='preflight':
        preflight()
    else:
        arm=sys.argv[2]
        configure(arm)
        {'train':runner.train,'witness':runner.witness,'terminal':evaluate_end}[job](arm)
