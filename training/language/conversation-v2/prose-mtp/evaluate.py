from mtp import *
import math
enc,pieces,_=r.tokenizer('A')

def load(arm,k):
    m,h,opt=setup()
    if k:
        r.ROOT=parent if arm=='A' else root
        s=r.git_state(arm,k)
        m.load_state_dict(s['model'])
        if arm=='B':
            h.load_state_dict(s['aux'])
    return m.eval(),h.eval()

def raw(tokens):
    return b''.join(pieces[i] for i in tokens)

def ce(m,x,y):
    return [-v for v in r.score(m,x,y)]

def generate(m,x,limit,rng=None):
    tokens=[]
    size=0
    stop='token_limit'
    for _ in range(160):
        if len(x)+len(tokens)>=256:
            stop='context'
            break
        logits=m(torch.tensor([x+tokens]))[0,-1]
        token=int(logits.argmax()) if rng is None else int(torch.multinomial(logits.softmax(0),1,generator=rng))
        tokens.append(token)
        size+=len(pieces[token])
        if token==2:
            stop='EOS'
            break
        if size>=limit:
            stop='byte_limit' if size==limit else 'byte_overshoot'
            break
    data=raw(tokens)
    return dict(tokens=tokens,hex=data.hex(),text=data.decode(errors='replace'),stop=stop)

def aux_score(m,h,x,y):
    a,b=forward(m,h,torch.tensor([x+y]))
    scores=b[0,len(x)-1:len(x)+len(y)-2].log_softmax(-1)
    gold=torch.tensor(y[1:])
    top=scores.topk(5).indices
    return dict(nll=(-scores.gather(1,gold[:,None])).flatten().tolist(),
                top1=(top[:,0]==gold).tolist(),top5=(top==gold[:,None]).any(1).tolist(),
                mass=scores[:,[2,16,38,*range(54,64)]].exp().mean(0).tolist())

@torch.inference_mode()
def score_point(arm,k):
    m,h=load(arm,k)
    cases=read(root/'DEV.json')+read(parent/'DEV.json')
    for study in ['prose-depth-6m','prose-span-infilling']:
        cases.extend(row for row in read(base/study/'DEV.json') if row['panel']=='independent')
    rows=[]
    for case in cases:
        x,y,_=r.boundary(enc,r.raw_case(case,'prefix'),r.raw_case(case,'gold'))
        rows.append(dict(id=case['id'],panel=case['panel'],x=x,y=y))
    for i,row in enumerate(rows):
        x,y=row['x'],row['y']
        row['gold']=ce(m,x,y)
        if i<44:
            other=min((j for j in range(44) if i!=j),key=lambda j:abs(len(x)-len(rows[j]['x'])))
            z=rows[other]['x']
            row.update(other=other,wrong=ce(m,z,y),bos=ce(m,[1],y))
            if arm=='B':
                row['aux']=aux_score(m,h,x,y)
        if i<44 or row['panel']=='caption':
            row['out']=generate(m,x,96 if row['panel']=='caption' else 216)
    cross=[]
    for pair in read(base/'prose-context-fit/CROSSED.json'):
        left,right=pair['left'],pair['right']
        cross.append([[sum(ce(m,x,v['gold']))/len(raw(v['gold'])) for v in (left,right)]
                      for x in (left['prefix'],right['prefix'],[1])])
    save(f'{arm}-{k}.json.gz',dict(rows=rows,cross=cross))
    if k==5476:
        for i in range(24):
            save(f'samples/{arm}-{i}.json.gz',[generate(m,rows[i]['x'],216,torch.Generator().manual_seed(149000+16*i+j)) for j in range(16)])

@torch.inference_mode()
def history(k):
    rows=[read(root/f'{arm}-{k}.json.gz')['rows'][:44] for arm in 'AB']
    models=[load(arm,k)[0] for arm in 'AB']
    result=[]
    for a,b in zip(*rows):
        x,y=a['x'],a['y']
        n=min([len(y)]+[len(row['out']['tokens']) for row in (a,b)])
        losses=[]
        for m in models:
            histories=[]
            for seq in (y,a['out']['tokens'],b['out']['tokens']):
                logits=m(torch.tensor([x+seq[:n-1]]))[0,len(x)-1:]
                histories.append(F.cross_entropy(logits,torch.tensor(y[:n]),reduction='none').tolist())
            losses.append(histories)
        result.append(dict(n=n,bytes=len(raw(y[:n])),excluded=len(y)-n,losses=losses))
    save(f'history-{k}.json.gz',result)

if __name__=='__main__':
    for k in points:
        for arm in 'AB':
            if not (root/f'{arm}-{k}.json.gz').exists():
                score_point(arm,k)
        history(k)
    score_point('B',read(root/'PLAN.json')['compute'])
