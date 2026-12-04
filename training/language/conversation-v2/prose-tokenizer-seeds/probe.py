"""Compare complete next-token probability vectors on fixed raw-byte histories."""
from collections import defaultdict
import math
from study import AB,C,ROOT,common,runner,tokenizer

HISTORIES={
    'normal':'','lf1':'\n','lf2':'\n'*2,'lf4':'\n'*4,'lf8':'\n'*8,'lf16':'\n'*16,
    'space8':' '*8,'itos':'そをいといといと','year':'19年によっており、19年によっており、'
}

def old_state(arm):
    root=runner.ROOT
    runner.ROOT=C if arm=='C' else AB
    try:
        return runner.git_state('B' if arm=='C' else arm,1794)
    finally:
        runner.ROOT=root

def classify(piece):
    piece=piece.lstrip()
    if piece[:1].isdigit():
        return 'digit'
    return 'body_or_punctuation'

@runner.torch.inference_mode()
def main():
    all_cases=[r for r in common.read(ROOT/'DEV.json') if r['panel']=='independent'][:8]
    for arm in 'ABC':
        enc,pieces,tok_sha=tokenizer(arm)
        for seed in ('old','new'):
            if seed=='old':
                s=old_state(arm)
                assert s['tokenizer_sha']==tok_sha
                model,_=runner.setup()
                model.load_state_dict(s['model'])
                del s
            else:
                model,_=runner.restore(arm,runner.git_state(arm,1794))
            model.eval()
            rows=[]
            for row in all_cases:
                for key,extension in HISTORIES.items():
                    raw=row['prefix']+extension
                    x=[1]+enc(raw)
                    assert len(x)<=256 and b''.join(pieces[i] for i in x)==raw.encode()
                    logp=model(runner.torch.tensor([x]))[0,-1].log_softmax(-1)
                    prob=logp.exp()
                    groups=defaultdict(float)
                    for i,(p,b) in enumerate(zip(prob.tolist(),pieces,strict=True)):
                        if i==2: label='EOS'
                        elif i<6: label='other_special'
                        elif b.startswith(b'\n'): label='starts_lf'
                        elif b.startswith(b' '): label='starts_ascii_space'
                        else: label=classify(b)
                        groups[label]+=p
                    rows.append(dict(id=row['id'],history=key,raw=raw.encode().hex(),tokens=x,
                            tokenizer_sha=tok_sha,logp=logp.tolist(),groups=groups,
                            ascii_lf=prob[16].item(),ascii_space=prob[38].item(),
                            entropy=float(-(logp*prob).sum())))
            common.save(f'PROBE-{arm}-{seed}.json.gz',rows)

if __name__=='__main__':
    main()
