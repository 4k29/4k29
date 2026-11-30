"""Show blinded greedy completions and record explicit per-input judgments."""
import random
import sys
from weights import ROOT,OLD,BASE,PARENT,PIECES,load,save

def rows(name):
    if name.startswith('A-'):
        point=name.split('-')[1]
        if point=='985':
            depth=BASE/'prose-depth'
            old=load(depth/'A-985-eval.json.gz')['rows']
            scores=load(depth/'A-985-extra.json')['scores']
            for r in old:
                if r['panel']=='independent':r['panel']='depth24'
                if r['id'] in scores:
                    gold=scores[r['id']]
                    r.update({k:gold[k] for k in ('gold','ref','first')})
                    for i,v in gold['self_logp'].items():r['steps'][int(i)]['ref']=v
            dev=BASE/'prose-development'
            return old+load(dev/'monitor-985.json.gz')['rows']+load(dev/'holdout-985.json.gz')['rows']+load(OLD/'holdout-start.json.gz')['rows']+load(PARENT/'heldout-start.json.gz')['rows']
        old=load(OLD/f'B-{point}.json.gz')['rows']
        if point in {'1471','1959'}:
            old+=load(PARENT/f'A-{point}-extra.json.gz')['rows']
        if point=='1959' and (ROOT/'A-1959-extra36.json.gz').exists():old+=load(ROOT/'A-1959-extra36.json.gz')['rows']
        if point=='2935':old+=load(OLD/'holdout-B.json.gz')['rows']+load(PARENT/'heldout-A.json.gz')['rows']
        return old
    return load(ROOT/f'{name}.json.gz')['rows']

def hidden(names):
    out=[(n,r) for n in names.split(',') for r in rows(n) if r['panel']!='train']
    random.Random('sentence-136:'+names).shuffle(out)
    return out

def display(names,group,lo,hi):
    import re
    dev={r['id']:r for r in load(ROOT/'DEV.json')+load(OLD/'DEV.json')+load(PARENT/'DEV.json')}
    for i,(_,row) in enumerate(hidden(names)):
        if not lo<=i<hi or (row['panel']=='caption')!=(group=='caption'):continue
        if row['text'] is None or not row['text'].strip():continue
        prompt=b''.join(PIECES[j] for j in dev[row['id']]['prefix']).decode(errors='replace')
        body=re.sub(r'([ \n0-9])\1{5,}',r'\1〈連続〉',row['text']).strip()
        print(i,prompt[:52],body.replace('\n','⏎'),row['stop'])

FLAGS=dict(r='意味の継続を妨げる改行・空白・語句・数字の反復',u='語法の崩れ・断片',x='無関係な内容への逸脱',
           s='自然で話題に沿う新規一文',t='自然で意味のつながる新規二文',k='関連する話題を明確に維持',
           p='自然な短文補完',c='節は読めるが自然な新規一文は未成立',e='短い空白または空の出力',v='UTF-8不成立')

def record(names,values):
    path=ROOT/'REVIEW.json'
    data=load(path) if path.exists() else {}
    custom={int(k):v for k,v in (arg.split(':',1) for arg in values)}
    for i,(name,row) in enumerate(hidden(names)):
        flag=custom.get(i)
        if flag is None:
            if row['text'] is None:flag='v'
            elif not row['text'].strip():flag='r' if row['repeat'] else 'e'
            else:continue
        tags=set(flag)
        assert tags and tags<=FLAGS.keys()
        data.setdefault(name,{})[row['id']]=dict(index=i,reason='。'.join(FLAGS[k] for k in sorted(tags)),
            one=bool(tags&{'s','t'}),two='t'in tags,topic=bool(tags&{'s','t','k'}),
            caption='p'in tags,harmful='r'in tags,drift='x'in tags,
            proper_end=row['stop']=='EOS' and bool(tags&{'s','t','p'}) and 'r' not in tags)
    save(path,data)

if __name__=='__main__':
    op,names,*args=sys.argv[1:]
    if op=='show':display(names,args[0],int(args[1]),int(args[2]))
    else:record(names,args)
