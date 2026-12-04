"""Evaluate input-specific gains with matched target tokens and explicit positions."""
import sys
from study import ROOT, PARENT, common, runner, inputs

def load(arm,k):
    if k==0:
        return runner.setup()[0]
    if arm=='B':
        return runner.restore(arm,runner.git_state(arm,k))[0]
    saved_root=runner.ROOT
    runner.ROOT=ROOT.parent/'prose-tokenizer-seeds'
    try:
        state=runner.git_state('A',k)
    finally:
        runner.ROOT=saved_root
    assert state['tokenizer_sha']==runner.tokenizer('A')[2]
    model,_=runner.setup()
    model.load_state_dict(state['model'])
    return model

def prepare(rows):
    enc,pieces,_=runner.tokenizer('A')
    data=[]
    peers=[runner.boundary(enc,r['prefix'].encode(),b'')[0][1:] for r in rows]
    for index,row in enumerate(rows):
        a=row['prefix'].encode()
        b=row['gold'].encode()
        x,y,forced=runner.boundary(enc,a,b)
        if row['panel']=='independent':
            assert len(x)+len(y)<=257 and len(b)<=216
        elif len(x)+len(y)>257:
            continue
        assert all(t not in (0,1,2) for t in y)
        assert b''.join(pieces[t] for t in y)==b
        short=[1]
        other=None
        if row['panel']=='independent' and '。' in row['gold']:
            second,third=row['gold'].split('。',1)
            second=(second+'。').encode()
            third=third.encode()
            x,y,forced=runner.boundary(enc,a+second,third)
            short=[1]+runner.encode_raw(enc,second)
            matching=sorted((j for j in range(len(rows)) if j!=index),
                            key=lambda j:(abs(len(peers[j])-(len(x)-len(short))),j))
            chosen=matching[0]
            other=[1]+peers[chosen]+short[1:]
        else:
            chosen=min((j for j in range(len(rows)) if j!=index and len(peers[j])+1+len(y)<=257),key=lambda j:abs(len(peers[j])+1-len(x)))
            other=[1]+peers[chosen]
        assert len(x)+len(y)<=257 and len(other)+len(y)<=257
        term=lambda ids:set(ids)-{1}
        overlap=lambda h:len(term(h)&term(y))
        data.append(dict(id=row['id'],gold=y,gold_bytes=b''.join(pieces[t] for t in y).hex(),
                         prefix=x,short=short,other=other,other_id=rows[chosen]['id'],
                         overlap=[overlap(h) for h in (x,short,other)],forced=forced))
    return data

@runner.torch.inference_mode()
def run(arm,k,final=False):
    model=load(arm,k)
    model.eval()
    cases=common.read(ROOT/('DIAG-INDEPENDENT.json' if final else 'DIAG-LEGACY.json'))
    rows=[]
    for row in cases:
        gold=row['gold']
        profiles={}
        for label,prefix in (('normal',row['prefix']),('short',row['short']),('other',row['other'])):
            logp=runner.score(model,prefix,gold)
            profiles[label]=dict(logp=logp,positions=list(range(len(prefix)-1,len(prefix)-1+len(gold))))
        rows.append(dict(**row,profiles=profiles))
    suffix='-independent' if final else ''
    common.save(f'DIAG-{arm}-{k}{suffix}.json.gz',rows)
    if final:
        runner.evaluate(model,arm,k,independent=True)

if __name__=='__main__':
    arm,k=sys.argv[1],int(sys.argv[2])
    run(arm,k,len(sys.argv)>3)
