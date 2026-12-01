"""Display greedy sequences without arm labels and store per-case judgments."""
import random
import re
from fit import *

FLAGS={'p':'prefix込みの自然なcaption','s':'話題に沿う新規一文','t':'意味のつながる新規二文',
       'k':'話題に沿う語句や節','x':'無関係な内容への逸脱','r':'意味継続を損なう反復',
       'u':'自然な文章成立なし','e':'短い書式のみ、または空','v':'UTF-8不成立'}

def baseline_names():
    return [f'start-{START}']+[f'A-{s}' for s in STAGES[1:]]

def new_names():
    return [f'{a}-{s}' for a in 'BC' for s in STAGES[1:]]

def key(row):
    raw=json.dumps([row['id'],row['generated'],row['stop']])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]

def traces():
    fixed_ids={r['id'] for r in [r for r in previous.regular() if r['panel']=='signal-holdout'][:4]}
    for name in baseline_names()+new_names()+[f'HELDOUT-{s}' for s in ('start','A','B','C')]:
        root=PARENT if name in baseline_names() else ROOT
        normal=root/f'{name}.json.gz'
        fixed=root/f'FIXED-{name}.json.gz'
        if normal.exists():
            rows=load(normal)['rows']
            if name in baseline_names():
                rows=[r for r in rows if r['panel'] in {'fixed','extra','train','caption'}]
            for r in rows:yield name,False,r
        if fixed.exists():
            for r in load(fixed):
                if r['id'] in fixed_ids:yield name,True,r

def inherit():
    cache=load(ROOT/'REVIEW.json') if (ROOT/'REVIEW.json').exists() else {}
    old=load(PARENT/'CASES.json')
    for name in baseline_names()+[f'B-{s}' for s in STAGES[1:]]:
        for fixed in (False,True):
            label=('FIXED-' if fixed else '')+name
            path=PARENT/(label+'.json.gz')
            blob=load(path)
            for r in blob if fixed else blob['rows']:
                n=r['id']+(':'+r['condition'] if fixed else '')
                if n in old.get(label,{}):
                    cache.setdefault(key(r),dict(flags=old[label][n]['flags'],basis='同一ID・token・停止理由の継承'))
    save(ROOT/'REVIEW.json',cache)

def automatic(r):
    t=r['text']
    if t is None:return 'v'
    if not t.strip():return 'r' if len(r['generated'])>=8 else 'e'
    return None

def pending():
    cache=load(ROOT/'REVIEW.json')
    result={}
    seen=set()
    for name,fixed,r in traces():
        if r.get('panel')=='train':continue
        k=key(r)
        if k in cache or k in seen or automatic(r):continue
        seen.add(k)
        group='recovery' if fixed else ('heldout' if name.startswith('HELDOUT') else
                                      'caption' if r.get('panel')=='caption' else 'legacy')
        result.setdefault(group,{})[k]=r
    return result

def display(group):
    cases={r['id']:r for r in previous.regular()+load(ROOT/'FREE.json')}
    rows=pending().get(group,{})
    order=sorted(rows)
    random.Random('context-fit-138:'+group).shuffle(order)
    print('remaining',len(rows))
    for k in order:
        r=rows[k]
        context=b''.join(ratio['PIECES'][t] for t in cases[r['id']]['prefix']).decode()
        text=r['text']
        if group!='caption':
            text=re.sub(r'([ \n0-9])\1{4,}',lambda m:f'〈{m[1]!r}×{len(m[0])}〉',text)
            text=re.sub(r'([^〈〉\n]{2,14}?)\1{3,}',lambda m:f'〈{m[1]}×{len(m[0])//len(m[1])}〉',text)
        print(k,context,text,r['stop'])

def record(items):
    path=ROOT/'REVIEW.json'
    cache=load(path)
    for entry in items:
        k,tags=entry.split(':')
        assert tags and set(tags)<=FLAGS.keys()
        cache[k]=dict(flags=tags,basis='モデル非表示の個別判定')
    save(path,cache)

def judgments():
    cache=load(ROOT/'REVIEW.json')
    out={}
    for name,fixed,r in traces():
        if r.get('panel')=='train':continue
        k=key(r)
        q=cache.get(k) or dict(flags=automatic(r),basis='空・書式のみ・非UTF8の機械確認')
        assert q['flags'],(name,k,r['id'])
        panel=('FIXED-' if fixed else '')+name
        case=r['id']+(':'+r['condition'] if fixed else '')
        tags=set(q['flags'])
        out.setdefault(panel,{})[case]=dict(**q,reason='。'.join(FLAGS[t] for t in sorted(tags)),
            one=bool(tags&{'s','t'}),two='t'in tags,topic=bool(tags&{'s','t','k'}),
            caption='p'in tags,harmful='r'in tags,drift='x'in tags,
            proper_end=r['stop']=='EOS' and bool(tags&{'s','t','p'}) and 'r'not in tags)
    save(ROOT/'CASES.json',out)
    return out

if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op=='inherit':inherit()
    elif op=='pending':print({k:len(v) for k,v in pending().items()})
    elif op=='show':display(*args)
    elif op=='record':record(args)
    elif op=='verify':judgments()
