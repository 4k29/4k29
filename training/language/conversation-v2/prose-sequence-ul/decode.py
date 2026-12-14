from ul import *
@torch.inference_mode()
def many(m,prompts,limit=216,seeds=None,cap=160):
    m.eval()
    n=len(prompts)
    if not n:return []
    if n>32:return sum([many(m,prompts[j:j+32],limit,seeds[j:j+32] if seeds else None,cap) for j in range(0,n,32)],[])
    active=[True]*n
    cache=torch.empty((8,2,n,4,256,80))
    seq=[p.copy() for p in prompts]
    stops=['context']*n
    rng=[torch.Generator().manual_seed(s) for s in seeds] if seeds else None
    for pos in range(255):
        if not any(active):break
        x=m.token(torch.tensor([[s[pos] if active[j] else 0] for j,s in enumerate(seq)]))+m.position.weight[pos]
        for idx,b in enumerate(m.blocks):
            q,k,v=[a.view(n,1,4,80).transpose(1,2) for a in b.qkv(b.ln1(x)).chunk(3,-1)]
            cache[idx,0,:,:,pos:pos+1]=k
            cache[idx,1,:,:,pos:pos+1]=v
            a=F.scaled_dot_product_attention(q,*cache[idx,:,:,:,:pos+1]).reshape(n,1,320)
            x=x+b.proj(a)
            x=x+b.fc2(F.gelu(b.fc1(b.ln2(x)),approximate='tanh'))
        z=F.linear(m.norm(x[:,0]),m.token.weight)
        for j,s in enumerate(seq):
            if not active[j] or len(s)>pos+1:continue
            t=int(torch.multinomial(z[j].softmax(0),1,generator=rng[j])) if seeds else int(z[j].argmax())
            s.append(t)
            out=s[len(prompts[j]):]
            if t==2:stops[j]='EOS'
            elif len(raw(out))>=limit:stops[j]='bytes'
            elif len(out)>=cap:stops[j]='tokens'
            else:continue
            active[j]=False
    def wrap(s,stop):
        data=raw(s)
        return dict(tokens=s,hex=data.hex(),text=data.decode(errors='replace'),stop=stop)
    return [wrap(s[len(p):],stop) for s,p,stop in zip(seq,prompts,stops)]
