"""Matched byte-budget causal training with complete within-study states."""
import io
import math
import re
import resource
import runpy
import subprocess
import time
from common import *
from eval_core import byte_payload, repeated_gram
import torch
from torch.nn import functional as F
from model import Decoder

CONFIG = dict(vocabulary=3997, context=256, dim=320, heads=4, hidden=1280, dropout=.1, layers=8)
SEED = 139801
DROPOUT_SEED = 139802
helpers = runpy.run_path(str(BASE/'prose-depth/train.py'))

def setup():
    torch.manual_seed(SEED)
    model = Decoder(CONFIG.copy())
    opt = torch.optim.AdamW(model.parameters(), lr=.0002, betas=(.9,.999), eps=1e-8, weight_decay=.05)
    torch.manual_seed(DROPOUT_SEED)
    return model, opt

def inputs(locked=True):
    budget = read(ROOT/'BUDGET.json')
    if locked:
        plan = read(ROOT/'PLAN.json')
        for filename, digest in plan['sha256'].items():
            assert sha((ROOT/filename).read_bytes()) == digest, filename
    return budget, read(ROOT/'SCHEDULE.json.gz')

def batch(arm, item):
    return helpers['make_batch']([r[3 if arm=='A' else 4] for r in item['rows']])

def step(arm, model, opt, item, cursor):
    start, cpu = time.monotonic(), time.process_time()
    x,y=batch(arm,item)
    stats=helpers['update'](model,opt,x,y,item['lr'])
    stats.update(step=cursor, byte_count=item['bytes'], cumulative=item['cumulative'],
                 seconds=time.monotonic()-start, cpu=time.process_time()-cpu,
                 rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    assert math.isfinite(stats['loss']) and math.isfinite(stats['delta'])
    return stats

def state(arm,m,opt,cursor,ledger,budget):
    return dict(arm=arm, config=m.config, model=m.state_dict(), optimizer=opt.state_dict(),
                rng=torch.get_rng_state(), cursor=cursor, ledger=ledger, optimizer_step=cursor,
                tokenizer_sha=budget['tokenizers'][arm=='B'], plan_sha=sha((ROOT/'PLAN.json').read_bytes()))

def write_pt(name, value):
    p=output(name)
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=output(str(p)+'.tmp')
    torch.save(value,tmp)
    tmp.replace(p)

def archive(arm,k,value):
    folder=f'artifacts/{arm}-{k}'
    filename=folder+'/rolling.pt'
    write_pt(filename,value)
    raw=hashlib.sha256()
    pieces=[]
    with output(filename).open('rb') as f:
        while data:=f.read(32*1024*1024):
            path=f'part-{len(pieces):03}.bin'
            output(folder+'/'+path).write_bytes(data)
            pieces.append(dict(path=path,bytes=len(data),sha=sha(data)))
            raw.update(data)
    save(folder+'/checkpoint.json',dict(parts=pieces,sha=raw.hexdigest(),bytes=sum(p['bytes'] for p in pieces)))
    output(filename).unlink()

def restore(arm,saved):
    assert saved['arm']==arm and saved['tokenizer_sha']==tokenizer(arm)[2]
    assert saved['plan_sha']==sha((ROOT/'PLAN.json').read_bytes())
    model,opt=setup()
    assert model.config==saved['config']
    model.load_state_dict(saved['model'])
    opt.load_state_dict(saved['optimizer'])
    torch.set_rng_state(saved['rng'])
    return model,opt

def git_state(arm,k):
    folder=ROOT/f'artifacts/{arm}-{k}'
    manifest=read(folder/'checkpoint.json')
    stream=io.BytesIO()
    for part in manifest['parts']:
        path=(folder/part['path']).relative_to(REPO)
        data=subprocess.check_output(['git','show',f'HEAD:{path}'],cwd=REPO)
        assert len(data)==part['bytes'] and sha(data)==part['sha']
        stream.write(data)
    assert stream.tell()==manifest['bytes'] and sha(stream.getbuffer())==manifest['sha']
    stream.seek(0)
    return torch.load(stream,map_location='cpu',weights_only=True)

def raw_case(case, key):
    return case[key].encode() if key in case else bytes.fromhex(case[key+'_hex'])

def encode_raw(enc, raw):
    try:
        return enc(raw.decode())
    except UnicodeDecodeError:
        text=raw.decode('utf8','surrogateescape')
        out=[]
        for s in re.split(r'([\udc80-\udcff])',text):
            out.extend([6+ord(s)-0xdc00] if len(s)==1 and 0xdc80<=ord(s)<=0xdcff else enc(s))
        return out

def score(model,x,y):
    if not y:
        return []
    assert 0<len(x) and len(x)+len(y)<=257
    log=model(torch.tensor([(x+y)[:-1]]))[0,len(x)-1:].log_softmax(-1)
    return log.gather(1,torch.tensor(y)[:,None]).flatten().tolist()

def boundary(enc,a,b):
    x,y=encode_raw(enc,a),encode_raw(enc,b)
    joint=encode_raw(enc,a+b)
    return [1]+x,y, x+y!=joint

def generate(model,prefix,pieces,byte_limit,token_limit=160):
    tokens=[]
    raw=0
    started=time.monotonic()
    reason='token_limit'
    for _ in range(token_limit):
        if len(prefix)+len(tokens)>=256:
            reason='context'
            break
        picked=int(model(torch.tensor([prefix+tokens]))[0,-1].argmax())
        tokens.append(picked)
        raw+=len(pieces[picked])
        if picked==2:
            reason='EOS'
            break
        if raw>=byte_limit:
            reason='byte_overshoot' if raw>byte_limit else 'byte_limit'
            break
    return dict(tokens=tokens,stop=reason,generated_bytes=raw,seconds=time.monotonic()-started,
                repeat=repeated_gram(tokens), **byte_payload(tokens,pieces))

@torch.inference_mode()
def evaluate(model,arm,k,independent=False):
    enc,pieces,_=tokenizer(arm)
    model.eval()
    rows=[]
    dev=[c for c in read(ROOT/'DEV.json') if (c['panel']=='independent')==independent]
    if not independent:
        plan=read(BASE/'modern-corpus/next-foundation/WORD_BOUNDARY_DIAGNOSIS_PLAN.json')
        for r in plan['cases']:
            for condition in ('original_prefix_text','actual_word_complete_prefix_text'):
                dev.append(dict(id=r['id']+':'+condition,panel='boundary',prefix=r[condition],gold=''))
    for case in dev:
        a,b=(raw_case(case,key) for key in ('prefix','gold'))
        context,target,forced=boundary(enc,a,b)
        assert b''.join(pieces[i] for i in context)==a
        assert b''.join(pieces[i] for i in target)==b
        logp=score(model,context,target) if len(context)+len(target)<=257 else None
        limit=96 if case['panel'] in {'caption','boundary'} else 216
        output_row=generate(model,context,pieces,limit)
        diagnostic=[]
        if independent and output_row['strictUtf8']:
            gold=b.decode()
            own=output_row['text']
            for offset in (0,4,8,16,32):
                if len(own)<offset or len(gold)<offset+4:
                    continue
                tail=gold[offset:offset+4].encode()
                original=boundary(enc,a+gold[:offset].encode(),tail)
                generated=boundary(enc,a+own[:offset].encode(),tail)
                if max(len(x)+len(y) for x,y,_ in (original,generated))<=257:
                    diagnostic.append(dict(offset=offset,reference_start_byte=len(gold[:offset].encode()),
                       bytes=len(tail), gold_logp=score(model,*original[:2]),
                       self_logp=score(model,*generated[:2]), forced=[original[2],generated[2]]))
        rows.append(dict(id=case['id'],panel=case['panel'],prefix_bytes=a.hex(),gold_bytes=b.hex(),
                         prefix=context,target=target,forced=forced,logp=logp,self_history=diagnostic,**output_row))
    save(f'EVAL-{arm}-{k}'+('-independent' if independent else '')+'.json.gz',rows)
    if independent:
        return
    crossed=[]
    for pair in read(BASE/'prose-context-fit/CROSSED.json'):
        pairrows=[]
        for source_name in ('left','right'):
            for target_name in ('left','right'):
                a,b=pair[source_name]['x'].encode(),pair[target_name]['y'].encode()
                x,y,forced=boundary(enc,a,b)
                ref=score(model,x,y)
                bare=score(model,[1],y)
                pairrows.append(dict(context=source_name,target=target_name,bytes=len(b),logp=ref,
                                     forced=forced,bos_logp=bare))
        crossed.append(dict(id=pair['id'],rows=pairrows))
    save(f'CROSS-{arm}-{k}.json.gz',crossed)

def benchmark():
    budget,schedule=inputs(False)
    picks=[i*len(schedule)//12 for i in range(12)]
    measurements={}
    for arm in 'AB':
        model,opt=setup()
        records=[step(arm,model,opt,schedule[i],j) for j,i in enumerate(picks,1)]
        measurements[arm]=dict(updates=records,parameters=sum(p.numel() for p in model.parameters()),
            transformer=sum(p.numel() for p in model.blocks.parameters()), token_embedding=model.token.weight.numel())
    save('BENCHMARK.json',measurements)

def train(arm):
    budget,schedule=inputs()
    rolling=f'rolling/{arm}.pt'
    path=output(rolling)
    if path.exists():
        saved=torch.load(path,map_location='cpu',weights_only=True)
        model,opt=restore(arm,saved)
        k,ledger=saved['cursor'],saved['ledger']
        del saved
    else:
        model,opt=setup()
        k,ledger=0,[]
    log=output(f'{arm}-LEDGER.jsonl')
    if log.exists():
        last=log.read_text().splitlines()
        if len(last)>k:
            save(f'DISCARDED-{arm}-{time.time_ns()}.json',[json.loads(r) for r in last[k:]])
    log.write_text(''.join(json.dumps(r)+'\n' for r in ledger))
    points=budget['points']
    for idx in range(k,len(schedule)+1):
        if idx>k:
            stats=step(arm,model,opt,schedule[idx-1],idx)
            if idx==points[2]+1:
                stats['digest']=helpers['digest'](model,opt)
            ledger.append(stats)
            with log.open('a') as file:
                file.write(json.dumps(stats)+'\n')
        if idx and (idx%80==0 or idx in points):
            write_pt(rolling,state(arm,model,opt,idx,ledger,budget))
        if idx in points:
            if idx in points[2:] and not output(f'artifacts/{arm}-{idx}/checkpoint.json').exists():
                archive(arm,idx,state(arm,model,opt,idx,ledger,budget))
            if not output(f'CROSS-{arm}-{idx}.json.gz').exists():
                evaluate(model,arm,idx)
        if idx%80==0 or idx in points:
            print(arm,idx,ledger[-1]['loss'] if ledger else None,flush=True)

def witness(arm):
    budget,schedule=inputs()
    k=budget['points'][2]
    saved=git_state(arm,k)
    model,opt=restore(arm,saved)
    stats=step(arm,model,opt,schedule[k],k+1)
    ref=[json.loads(r) for r in (ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()][k]
    digest=helpers['digest'](model,opt)
    assert digest==ref['digest']
    assert all(stats[p]==ref[p] for p in ('targets','loss','norm','delta','step','lr','byte_count'))
    save(f'RESUME-{arm}.json',dict(step=k+1,digest=digest,discarded=1))

def terminal():
    budget,_=inputs()
    for arm in 'AB':
        k=budget['points'][-1]
        model,_=restore(arm,git_state(arm,k))
        evaluate(model,arm,k,independent=True)

if __name__=='__main__':
    command=sys.argv[1]
    if command=='benchmark':benchmark()
    elif command=='train':train(sys.argv[2])
    elif command=='witness':witness(sys.argv[2])
    elif command=='terminal':terminal()
