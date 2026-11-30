"""Matched teacher streams with whitespace-only recovery histories."""
import collections
import gzip
import json
import re
import runpy
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
sys.path.insert(0,str(BASE/'prose-sentence-signal'))
import weights as util
ratio=runpy.run_path(str(BASE/'prose-ratio/run.py'))
torch=ratio['torch']
PIECES=util.PIECES
load,save,sha=util.load,util.save,util.sha
START=2935
PROBE=BASE/'prose-ratio/artifacts/B-2935'
SPACE={16,38}

def start():
    state=ratio['git_checkpoint'](PROBE)
    assert state['cursor']==state['optimizer_step']==START
    assert sum(row['targets'] for row in state['ledger'])==1_999_899
    m,o=ratio['restore']('A',state)
    assert {int(s['step']) for s in o.state.values()}=={START}
    return m,o

def batch(rows, arm):
    seqs=[]
    for r in rows:
        ids=r['tokens']
        targets=ids[1:r['take']+1]+[-100]*(len(ids)-1-r['take'])
        edit=r.get('insert') if arm=='B' else None
        if edit:
            k,extra=edit
            assert 0<k<=r['take'] and all(t in SPACE for t in extra)
            ids=ids[:k]+extra+ids[k:]
            targets=targets[:k-1]+[-100]*len(extra)+targets[k-1:]
        assert len(ids)<=257
        seqs.append((ids[:-1],targets))
    width=max(len(x) for x,_ in seqs)
    x=torch.zeros((len(seqs),width),dtype=torch.long)
    y=torch.full_like(x,-100)
    for j,(ids,targets) in enumerate(seqs):
        x[j,:len(ids)]=torch.tensor(ids)
        y[j,:len(ids)]=torch.tensor(targets)
    return x,y

@torch.inference_mode()
def probes(model, prefix, gold, limit):
    model.eval()
    generated=[]
    trace=[]
    for i in range(min(limit,256-len(prefix))):
        q=model(torch.tensor([prefix+generated]))[0,-1].log_softmax(-1)
        t=int(q.argmax())
        p=q.exp()
        top=q.topk(5)
        trace.append(dict(top=list(zip(top.indices.tolist(),top.values.exp().tolist())),
            lf=float(p[16]),space=float(p[38]),eos=float(p[2]),ref=float(q[gold[i]]) if i<len(gold) else None,
            entropy=float(-(q*p).sum())))
        generated.append(t)
        if t==2:break
    return dict(generated=generated,steps=trace,stop='EOS' if generated[-1:]==[2] else 'budget',
                **ratio['old']['byte_payload'](generated,PIECES))

def candidate_boundary(seq):
    raw=b''.join(PIECES[t] for t in seq)
    try:text=raw.decode('utf-8')
    except UnicodeDecodeError:return None
    if util.QUOTES.search(text):return None
    for k in range(8,len(seq)-20):
        left=b''.join(PIECES[t] for t in seq[:k])
        if not left.endswith('。'.encode()):continue
        try:right=raw[len(left):].decode()
        except UnicodeDecodeError:continue
        if re.match(r'[^\s。！？、，]',right) and '。' in right:
            return k
    return None
