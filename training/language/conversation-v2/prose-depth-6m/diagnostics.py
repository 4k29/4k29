"""Paired-history and per-layer analysis on fixed checkpoints."""
import math
import re
import sys
from study import ROOT,BASE,PARENT,common,inputs,load,runner

T=runner.torch
MODES=('gold','A','B')
OFFSETS=(4,8,16,32)

def histories(ka,kb):
    sources=[common.read(ROOT/f'EVAL-{arm}-{k}-independent.json.gz') for arm,k in (('A',ka),('B',kb))]
    enc,_,_=runner.tokenizer('A')
    cases=[]
    excluded=[]
    for a,b in zip(*sources,strict=True):
        assert a['id']==b['id'] and a['prefix_bytes']==b['prefix_bytes'] and a['gold_bytes']==b['gold_bytes']
        prefix=bytes.fromhex(a['prefix_bytes'])
        gold=bytes.fromhex(a['gold_bytes']).decode()
        generation={'A':a,'B':b}
        for i in OFFSETS:
            reason=[]
            if len(gold)<i+4:
                reason.append('gold_too_short')
            for name,r in generation.items():
                if not r['strictUtf8']:
                    reason.append(name+'_invalid_utf8')
                elif len(r['text'])<i:
                    reason.append(name+'_end_'+r['stop'])
            if reason:
                excluded.append(dict(id=a['id'],offset=i,reasons=reason))
                continue
            ref=gold[i:i+4].encode()
            text=dict(gold=gold,**{n:r['text'] for n,r in generation.items()})
            x={name:runner.boundary(enc,prefix+p[:i].encode(),ref)[0] for name,p in text.items()}
            y=runner.encode_raw(enc,ref)
            if max(map(len,x.values()))+len(y)>257:
                excluded.append(dict(id=a['id'],offset=i,reasons=['context']))
                continue
            cases.append(dict(id=a['id'],offset=i,byte_offset=len(gold[:i].encode()),bytes=len(ref),positions={
                n:len(p)-1 for n,p in x.items()},x=x,y=y))
    return cases,excluded

def context_cases():
    enc,_,_=runner.tokenizer('A')
    dev=[r for r in common.read(ROOT/'DEV.json') if r['panel']=='independent']
    out=[]
    groups=(
        ('漆器','竹簡','エッチング','透かし'),
        ('掃除機','スプーン','備長炭'),
        ('オリーブ・オイル','パンプキンシードオイル','出汁'),
        ('チャービル','マジョラム','オレガノ','実生','播種'),
        ('サクソフォーン','金管楽器'),
        ('長押','土蔵'),
        ('聖母子と天使たち (マサイス)','デルフトの家の中庭',
         'フローラ (レンブラント、エルミタージュ美術館)','青いドレスの少女','ヤコブを祝福するイサク (ホーファールト・フリンク)'),
        ('ウーヒンゲン','オームデン'),
        ('パーライト','春日鉱山 (鹿児島県)'),
        ('OVice','GeoPort'),
    )
    label={f'ind:{title}':i for i,group in enumerate(groups) for title in group}
    for i,r in enumerate(dev):
        # Match by token length and by an observable topical category where possible.
        terms=lambda s:set(re.findall('[一-龯]{2,}|[ァ-ン]{2,}',s))
        second,third=r['gold'].split('。',1)
        second+='。'
        y=enc(third)
        x=[1]+enc(r['prefix']+second)
        ordinary=[(j,p,[1]+enc(p['prefix']+second)) for j,p in enumerate(dev) if i!=j]
        ordinary=[(j,p,t) for j,p,t in ordinary if len(t)+len(y)<=257]
        target=terms(r['prefix']+second)
        count=lambda p:len(target&terms(p['prefix']+p['gold']))
        group=label.get(r['id'])
        related_pool=[z for z in ordinary if group is not None and label.get(z[1]['id'])==group]
        other_pool=[z for z in ordinary if z not in related_pool]
        other=min(other_pool,key=lambda z:(abs(len(z[2])-len(x)),count(z[1]),z[1]['id']))
        related=min(related_pool or ordinary,key=lambda z:(abs(len(z[2])-len(x)),-count(z[1]),z[1]['id']))
        hist=dict(normal=x,short=[1]+enc(second),other=other[2],related=related[2])
        assert all(len(v)+len(y)<=257 for v in hist.values())
        out.append(dict(id=r['id'],x=hist,y=y,bytes=len(third.encode()),
                        alternate_id=other[1]['id'],related_id=related[1]['id'],
                        related_same_group=bool(related_pool),related_shared_terms=count(related[1]),position={m:len(v)-1 for m,v in hist.items()}))
    return out

@T.inference_mode()
def score_all(model,data):
    model.eval()
    return [dict(**r,logp={m:runner.score(model,x,r['y']) for m,x in r['x'].items()}) for r in data]

def layers(model,init,k):
    r=common.read(ROOT/'DEV.json')
    r=next(x for x in r if x['panel']=='independent')
    enc,_,_=runner.tokenizer('A')
    prefix=enc(r['prefix'])
    target=enc(r['gold'])
    x=T.tensor([[1]+prefix+target[:-1]])
    y=T.tensor(target)
    model.eval()
    rng=T.get_rng_state().clone()
    handles=[]
    stats={}
    n=x.shape[1]
    def activation(i):
        def hook(block,args,z):
            a=args[0].detach()
            stats.setdefault(i,{}).update(activation_l2=float(z.detach().norm()),
                residual_delta_l2=float((z.detach()-a).norm()))
        return hook
    def attention(i,heads):
        def hook(layer,args,z):
            q,key,_=z.detach().chunk(3,dim=-1)
            shape=lambda t:t.reshape(1,n,heads,-1).transpose(1,2)
            q,key=shape(q),shape(key)
            mat=(q@key.transpose(-2,-1))/math.sqrt(q.shape[-1])
            upper=T.ones((n,n),dtype=T.bool).triu(1)
            p=mat.masked_fill(upper,-float('inf')).softmax(-1)
            after=p[:,:,len(prefix)+1:,:]
            v=-(p*p.clamp_min(1e-30).log()).sum(-1).mean()
            stats.setdefault(i,{}).update(attention_entropy=float(v),
              preceding_mass=float(after[:,:,:,:len(prefix)+1].sum(-1).mean()))
        return hook
    for i,b in enumerate(model.blocks):
        handles.extend((b.register_forward_hook(activation(i)),b.qkv.register_forward_hook(attention(i,b.heads))))
    before={p:common.sha(t.detach().numpy().tobytes()) for p,t in model.named_parameters()}
    model.zero_grad(set_to_none=True)
    out=model(x)[0,len(prefix):]
    T.nn.functional.cross_entropy(out,y).backward()
    for handle in handles:
        handle.remove()
    for i,b in enumerate(model.blocks):
        stats[i].update(gradient_l2=math.sqrt(sum(float(p.grad.square().sum()) for p in b.parameters())),
            cumulative_param_delta_l2=math.sqrt(sum(float((p.detach()-q.detach()).square().sum())
                        for p,q in zip(b.parameters(),init.blocks[i].parameters(),strict=True))))
    assert T.equal(rng,T.get_rng_state())
    assert before=={p:common.sha(t.detach().numpy().tobytes()) for p,t in model.named_parameters()}
    return dict(id=r['id'],step=k,mask=[len(prefix),len(target)],blocks=stats,
        shared_embedding_gradient_l2=float(model.token.weight.grad.norm()),rng_unchanged=True,optimizer_calls=0)

def regression(k):
    original_read,original_save=runner.read,runner.save
    def read(path):
        return original_read(PARENT/'DEV.json' if path==ROOT/'DEV.json' else path)
    def save(name,rows):
        assert name==f'EVAL-B-{k}-independent.json.gz'
        original_save(f'EVAL-B-{k}-regression-independent.json.gz',rows)
    try:
        runner.read,runner.save=read,save
        runner.evaluate(load('B',k),'B',k,independent=True)
    finally:
        runner.read,runner.save=original_read,original_save

def main():
    budget,_=inputs()
    points=budget['points']
    cp=common.read(ROOT/'COMPUTE.json')['point']
    for ka,kb in [(k,k) for k in points]+[(points[-1],cp)]:
        suffix=f'{ka}-{kb}'
        if (ROOT/f'HISTORY-{suffix}.json.gz').exists():
            continue
        data,excluded=histories(ka,kb)
        context=context_cases()
        reports={}
        for arm,k in (('A',ka),('B',kb)):
            model=load(arm,k)
            reports[arm]=score_all(model,data)
            cfile=f'CONTEXT-{arm}-{k}.json.gz'
            if not (ROOT/cfile).exists():
                common.save(cfile,score_all(model,context))
            if ka==kb and k in (0,points[3],points[-1]):
                common.save(f'LAYERS-{arm}-{k}.json',layers(model,load(arm,0),k))
        common.save(f'HISTORY-{suffix}.json.gz',dict(scores=reports,excluded=excluded))

if __name__=='__main__':
    if len(sys.argv)>1:
        regression(int(sys.argv[1]))
    else:
        main()
