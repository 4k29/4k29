"""Blind the display, deduplicate exact case trajectories, and store individual judgments."""
import hashlib
import random
import re
from run import *

FLAGS={
    't':'同じ話題で意味のつながる自然な二文以上',
    's':'話題に沿う自然な新規一文',
    'k':'話題に沿う節や語句だが完成した新規文なし',
    'r':'空白・改行・数字・語句の反復で意味継続が止まる',
    'u':'文または文節が不成立',
    'x':'入力の話題を逸脱',
    'p':'入力と合わせて自然に成立する短文',
    'e':'生成内容なしまたは短い書式のみ',
    'v':'UTF-8不成立',
}

def archive_names():
    plan=load(ROOT/'PLAN.json')
    return ([(f'start-{START}',False)]+[(f'{a}-{s}',False) for a in ('A','B') for s in plan['evaluation_steps'][1:]]+
            [(f'HELDOUT-{a}',False) for a in ('start','A','B')]+
            [(f'FIXED-{a}-{s}',True) for a in ('A','B') for s in plan['evaluation_steps'][1:]]+
            [(f'FIXED-start-{START}',True)]+[(f'FIXED-HELDOUT-{a}',True) for a in ('start','A','B')])

def key(row):
    content=[row['id'],row['generated'],row['stop']]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()[:20]

def existing_cases():
    return {r['id']:r for r in regular()+load(ROOT/'DEV.json')}

def results():
    for name,fixed in archive_names():
        p=ROOT/f'{name}.json.gz'
        if not p.exists():continue
        rows=load(p)
        for r in rows if fixed else rows['rows']:
            if r.get('panel')!='train':
                yield name,fixed,r

def automatic(row):
    if row['text'] is None:return 'v'
    if not row['text'].strip():
        return 'r' if len(row['generated'])>=8 else 'e'
    if row['id'].startswith('recovery:'):return None
    # A whole continuation made of discourse connectives has no new subject,
    # action, or fact. Apply only to full-string matches with repeated words.
    pieces=(r'このような場合|このような場|この場合|このため|そのため|その後ろ|その後|この時代|'
            r'ろうとしている|ろうことができる|うとしている|うことができる|ろうと|ろう|うと|う|この地域|この地|地域|中心|によって|による|の中|中には|'
            r'には|において|おいて|おり|なって|いる|ある|いた|ます|ました|です|でした|'
            r'できる|とし|なり|など|で|は|に|と|の|た|て|、|。|[（）]|\s')
    stripped=re.sub(pieces,'',row['text'])
    marks=('その後','このため','この時代','地域')
    if not stripped and max(row['text'].count(word) for word in marks)>=4:
        return 'ru'
    if re.fullmatch(r'(?:\d|年)+',stripped) and (re.search(r'(\d)\1{7,}',stripped) or stripped.count('19年')>=4):
        return 'ru'
    return None

def parents():
    paths=[('prose-ratio','B-2935'),('prose-ratio','holdout-B'),('prose-boundary-weights','heldout-A'),
           ('prose-sentence-signal','heldout-A')]
    flagmap={'one':'s','two':'t','topic':'k','harmful':'r','drift':'x','caption':'p'}
    out={}
    for folder,name in paths:
        path=BASE/folder
        labels=load(path/'REVIEW.json').get(name,{})
        rows=load(path/f'{name}.json.gz')['rows']
        for row in rows:
            if row['id'] not in labels:continue
            label=labels[row['id']]
            out[key(row)]=dict(flags=''.join(tag for field,tag in flagmap.items() if label.get(field)) or 'u',
                               provenance=f'{folder}/{name}')
    return out

def pending():
    cache=load(ROOT/'REVIEW.json') if (ROOT/'REVIEW.json').exists() else {}
    groups={}
    cases=existing_cases()
    by_key={}
    for _,fixed,row in results():
        k=key(row)
        if automatic(row) or k in cache:continue
        panel='fixed' if fixed else row['panel']
        if panel not in ('fixed','caption','recovery-holdout'):panel='regression'
        if k in by_key:continue
        by_key[k]=row
        groups.setdefault(panel,[]).append(k)
    for panel,keys in groups.items():
        keys.sort()
        random.Random('recovery137:'+panel).shuffle(keys)
    return groups,by_key,cases

def display(panel,limit,compact=False):
    groups,rows,cases=pending()
    keys=groups.get(panel,[])
    print('remaining',len(keys))
    for k in keys[:limit]:
        row=rows[k]
        prefix=cases[row['id']]['prefix']
        text=b''.join(PIECES[t] for t in prefix).decode()
        body=row['text']
        if compact and len(body)>78:
            body=body[:52]+'［中略］'+body[-26:]
        print(k,row['id'],text[:35] if compact else text,repr(body),row['stop'])

def record(values):
    path=ROOT/'REVIEW.json'
    cache=load(path) if path.exists() else {}
    for spec in values:
        k,flags=spec.split(':')
        assert flags and set(flags)<=set(FLAGS)
        cache[k]=dict(flags=flags,provenance='blinded case review')
    save(path,cache)

def seed():
    path=ROOT/'REVIEW.json'
    cache=parents()
    if path.exists():cache.update(load(path))
    save(path,cache)

def classifications():
    cache=load(ROOT/'REVIEW.json')
    out={}
    for name,fixed,row in results():
        k=key(row)
        ans=cache.get(k) or dict(flags=automatic(row),provenance='deterministic empty/format-only/invalid/connective-only check')
        assert ans['flags'] is not None,(name,k)
        flags=ans['flags']
        case_extra={}
        if fixed:
            first=row['first_nonformat']
            case_extra['post_nonformat_4gram']=(ratio['old']['repeated_gram'](row['generated'][first:])
                                               if first is not None else None)
        out.setdefault(name,{})[row['id']+(':'+row['condition'] if fixed else '')]=dict(
            **ans,**case_extra,reason='。'.join(FLAGS[f] for f in flags),one=bool(set(flags)&{'s','t'}),
            two='t'in flags,topic=bool(set(flags)&{'k','s','t'}),caption='p'in flags,
            harmful='r'in flags,drift='x'in flags,
            proper_end=row['stop']=='EOS' and bool(set(flags)&{'s','t','p'}) and 'r'not in flags)
    save(ROOT/'CASES.json',out)
    return out

if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op=='show':display(args[0],int(args[1]),'compact' in args[2:])
    if op=='record':record(args)
    if op=='seed':seed()
    if op=='classify':classifications()
    if op=='pending':print({k:len(v) for k,v in pending()[0].items()})
