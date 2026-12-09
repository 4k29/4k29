"""Aggregate blinded judgements and independently reproducible numeric metrics."""
import json
import math
import re
import runpy
import statistics
import sys
from collections import Counter

from study import BASE, DEPTH, PARENT, POINTS, ROOT, common, points

OLD=BASE/'prose-tokenizer'
review=runpy.run_path(str(OLD/'assess.py'))
legacy=runpy.run_path(str(OLD/'summarize.py'))
fmt,table=legacy['fmt'],legacy['table']

def blind_restore(scope=None):
    import random
    cases={}
    for path in sorted(ROOT.glob('RESTORE-*.json.gz')):
        if scope is not None and path.name not in {*[f'RESTORE-{a}-5476.json.gz' for a in 'AB'],
                                                   f'RESTORE-B-{scope}.json.gz'}:
            continue
        for r in common.read(path):
            key=restore_key(r)
            if r['exact'] or not r['strictUtf8'] or r['nonEosContainsSpecialTokens'] or not r['text'].strip():
                continue
            cases[key]=r
    _,pieces,_=legacy['tokenizer']('A')
    keys=sorted(cases)
    random.Random('restore146|blinded').shuffle(keys)
    for key in keys:
        row=cases[key]
        prefix=row['inputs']['correct'][1:-1]
        prompt=b''.join('［MASK］'.encode() if t==5 else pieces[t] for t in prefix).decode()
        print(key,row['id'],repr(prompt),repr(bytes.fromhex(row['target_bytes']).decode()),repr(row['text']))

def restore_key(row):
    identity=[row['id'],row['target_bytes'],row['rawBytesHex'],row['pred']]
    return common.sha(json.dumps(identity,ensure_ascii=False).encode())[:18]

def restore_record(args):
    path=ROOT/'RESTORE_REVIEW.json'
    by_key=common.read(path) if path.exists() else {}
    for arg in args:
        key,label=arg.split(':')
        assert label in ('plausible','natural_but_unsupported','unusable')
        by_key[key]=label
    common.save(path,by_key)

def restoration(path,decisions):
    rows=common.read(path)
    result={}
    types={(r['id'],r['band']):r['semantic_kind'] for r in common.read(ROOT/'PROBE_TYPES.json')}
    for split in ('all','4-16','1-3','katakana','noun_compound','mixed_phrase',
                  *sorted(set(types.values()))):
        subset=[r for r in rows if split in ('all',r['band'],r['kind'],types[r['id'],r['band']])]
        stats=Counter()
        for r in subset:
            if r['exact']:
                label='exact'
            elif not r['strictUtf8'] or r['nonEosContainsSpecialTokens'] or not r['text'].strip():
                label='mechanical_reject'
            else:
                label=decisions.get(restore_key(r),'unreviewed')
            stats[label]+=1
        out=dict(n=len(subset),labels=stats,conditions={})
        for mode in ('correct','other','short','left','right'):
            matching=[r for r in subset if mode in r['scores']]
            nbytes=sum(len(bytes.fromhex(r['target_bytes'])) for r in matching)
            ntokens=sum(len(r['target']) for r in matching)
            total=-sum(sum(r['scores'][mode]) for r in matching)
            gain=sum(sum(r['scores']['correct'])-sum(r['scores'][mode]) for r in matching)
            same=[r for r in matching if len(r['inputs']['correct'])==len(r['inputs'][mode])]
            same_bytes=sum(len(bytes.fromhex(r['target_bytes'])) for r in same)
            out['conditions'][mode]=dict(n=len(matching),bytes=nbytes,tokens=ntokens,
                nll=total/ntokens if ntokens else None,
                bpb=total/(math.log(2)*nbytes) if nbytes else None,
                correct_gain=gain/(math.log(2)*nbytes) if nbytes else None,
                same_n=len(same),same_gain=sum(sum(r['scores']['correct'])-sum(r['scores'][mode]) for r in same)/
                      (math.log(2)*same_bytes) if same_bytes else None)
        result[split]=out
    return result

def generation(path,ratings):
    rows=common.read(path)
    panels={}
    for tag in sorted({r['panel'] for r in rows}):
        data=[r for r in rows if r['panel']==tag]
        vals=legacy['panel'](data,ratings)
        vals['caption_ids']=sorted(r['id'] for r in data if 'c' in ratings[r['id']]['tags'])
        vals['special_marker']=sum(5 in r['tokens'] for r in data)
        vals['lf_only']=sum(bool(raw:=bytes.fromhex(r['rawBytesHex'])) and not raw.strip(b'\n') for r in data)
        vals['space_only']=sum(bool(raw:=bytes.fromhex(r['rawBytesHex'])) and not raw.strip(b' ') for r in data)
        vals['first_eos']=sum(r['tokens']==[2] for r in data)
        vals['digit_loop']=sum(bool(re.search(r'[0-9０-９]{8,}|(?:19年[)、]?[、]?){3,}',r['text'] or ''))
                             for r in data)
        vals['phrase_loop']=sum(bool(p['repeat'] and len(p['repeat']['unit'])>1
                  and re.search('[一-龯ぁ-んァ-ン]',p['repeat']['unit'])) for p in vals['positions'])
        panels[tag]=vals
    return panels

def context(arm,k):
    rows=common.read(ROOT/f'CONTEXT-{arm}-{k}.json.gz')
    result={}
    for mode in ('normal','short','other'):
        logp=[r['logp'][mode] for r in rows]
        bytes_n=sum(r['bytes'] for r in rows)
        same=[r for r in rows if r['position'][mode]==r['position']['normal']]
        result[mode]=dict(bpb=-sum(map(sum,logp))/(math.log(2)*bytes_n),
           onset={n:-sum(sum(v[:n]) for v in logp)/sum(min(n,len(v)) for v in logp) for n in (1,4,8)},
           exact_length=len(same),same_gain=sum(sum(r['logp']['normal'])-sum(r['logp'][mode]) for r in same)/
               (math.log(2)*sum(r['bytes'] for r in same)) if same else None)
    return result

def history(ka,kb):
    payload=common.read(ROOT/f'HISTORY-{ka}-{kb}.json.gz')
    left,right=(payload['scores'][a] for a in 'AB')
    assert [(r['id'],r['offset'],r['y']) for r in left]==[(r['id'],r['offset'],r['y']) for r in right]
    output={}
    for label,ids in [('all',range(len(left))),('matched',[i for i,r in enumerate(left) if len(set(r['positions'].values()))==1])]:
        size=sum(left[i]['bytes'] for i in ids)
        output[label]=dict(windows=len(ids),bytes=size,models={
            arm:{mode:-sum(sum(rows[i]['logp'][mode]) for i in ids)/(math.log(2)*size) if size else None
                for mode in ('gold','A','B')} for arm,rows in [('A',left),('B',right)]})
    output['excluded']=Counter(reason for r in payload['excluded'] for reason in r['reasons'])
    return output

def costs(ledger):
    cpu=sum(r['cpu'] for r in ledger)
    wall=sum(r['seconds'] for r in ledger)
    res=dict(updates=len(ledger),cpu=cpu,wall=wall,teachers=sum(r['targets'] for r in ledger),
        bytes=sum(r['byte_count'] for r in ledger),restored=sum(r.get('restored',0) for r in ledger),
        nonpad=sum(r['nonpad'] for r in ledger),positions=sum(r['raw_positions'] for r in ledger),
        attn_proxy=sum(r.get('attention_proxy',(r['raw_positions']//r['length'])*r['length']**2 if 'length'in r else 0) for r in ledger),
        rss=max((r['rss_kib'] for r in ledger),default=0),clip=sum(r['clip'] for r in ledger),
        delta=sum(r['delta'] for r in ledger),norm=statistics.fmean(r['norm'] for r in ledger) if ledger else None,
        forwards=sum(r.get('forward',1) for r in ledger),
        backwards=sum(r.get('backward',1) for r in ledger))
    res['normal']=res['teachers']-res['restored']
    res['teachers_per_second']=res['teachers']/wall if wall else None
    return res

def collect():
    scores=review['judgments']()
    decisions=common.read(ROOT/'RESTORE_REVIEW.json')
    previous=common.read(PARENT/'CASES.json')
    cap_reference=common.read(BASE/'prose-document-context/CAPTION_REFERENCES.json')
    old_captions=common.read(PARENT/'EVAL-A-5476.json.gz')
    cap_reference['PR144_26']={'ids':[r['id'] for r in old_captions if r['panel']=='caption' and
                                     'c' in previous['EVAL-A-5476.json.gz'][r['id']]['tags']]}
    assert len(cap_reference['PR144_26']['ids'])==26
    groups={}
    for arm,source,steps in [('A',PARENT,POINTS),('B',ROOT,[0,*points()])]:
        ledger=[json.loads(x) for x in (source/f'{arm}-LEDGER.jsonl').read_text().splitlines()]
        result={}
        for k in steps:
            n=f'EVAL-{arm}-{k}'
            fixed=n+'.json.gz'
            v=generation(source/fixed,(previous if arm=='A' else scores)[fixed])
            h=n+'-independent.json.gz'
            new=generation(ROOT/h,scores[h])['independent']
            cap=set(v['caption']['caption_ids'])
            r=restoration(ROOT/f'RESTORE-{arm}-{k}.json.gz',decisions)
            result[k]=dict(fixed=v,new=new,restoration=r,context=context(arm,k),
                cross=legacy['cross'](source/f'CROSS-{arm}-{k}.json.gz'),cost=costs(ledger[:k]),
                caption_overlap={m:sorted(cap&set(x['ids'])) for m,x in cap_reference.items()},
                caption_missing={m:sorted(set(x['ids'])-cap) for m,x in cap_reference.items()})
            if k in POINTS:
                if arm=='A':
                    orig=source/h
                    d=h
                    d145=DEPTH/h
                    result[k]['regression']={
                        '144':generation(orig,previous[d])['independent'],
                        '145':generation(d145,common.read(DEPTH/'CASES.json')[d])['independent']}
                else:
                    result[k]['regression']={}
                    for label in ('144','145'):
                        name=n+f'-regression-{label}.json.gz'
                        result[k]['regression'][label]=generation(ROOT/name,scores[name])['independent']
        groups[arm]=result
    pairs={f'{k}-{k}':history(k,k) for k in POINTS}
    common.save('RESULTS.json',dict(groups=groups,history=pairs))
    data=[]
    rc=[]
    context_rows=[]
    for arm,gs in groups.items():
        for k,v in gs.items():
            y=v['cost']
            z=v['new']
            p=v['restoration']['all']
            c=v['context']
            data.append([arm,k,y['teachers'],y['restored'],fmt(y['cpu']),fmt(v['fixed']['fixed']['bpb']),
                fmt(z['bpb']),z['labels'].get('one',0),z['labels'].get('two',0),z['labels'].get('r',0),
                z['special_marker'],len(v['fixed']['caption']['caption_ids']),v['cross']['counts']['both']])
            cols=p['conditions']
            rc.append([arm,k,p['n'],p['labels'].get('exact',0),'—' if p['labels'].get('unreviewed',0) else p['labels'].get('plausible',0),p['labels'].get('unreviewed',0),
                *[fmt(cols[m]['bpb']) for m in ('correct','other','short','left','right')]])
            context_rows.append([arm,k,*[fmt(c[m]['bpb']) for m in ('normal','other','short')],
                c['other']['exact_length'],fmt(c['other']['same_gain']),*[fmt(c['normal']['onset'][n]) for n in (1,4,8)]])
    hr=[]
    for name,r in pairs.items():
        for mode,row in r.items():
            if mode=='excluded':
                continue
            hr.append([name,mode,row['windows'],row['bytes'],*[fmt(row['models'][a][m]) for a in 'AB' for m in ('gold','A','B')]])
    pieces=['# 学習曲線と評価',
        table(['条件','更新','教師','復元教師','CPU秒','固定BPB','独立BPB','一文','二文','有害反復','記号5','caption自然','交差両正解'],data),
        '## 復元診断',table(['条件','更新','件数','完全一致','妥当な別解','未審査','正常BPB','異前文BPB','短縮BPB','左のみBPB','右のみBPB'],rc),
        '## 通常入力の文脈診断',table(['条件','更新','正常BPB','異前文BPB','短縮BPB','同長件数','同長利得','先頭1NLL','先頭4NLL','先頭8NLL'],context_rows),
        '## 固定交差履歴',table(['更新','範囲','参照窓','bytes','A正解','AでA履歴','AでB履歴','B正解','BでA履歴','BでB履歴'],hr)]
    common.output('TABLES.md').write_text('\n\n'.join(pieces)+'\n')

if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='collect':
        collect()
    elif cmd=='blind':
        review['display'](*args)
    elif cmd=='record':
        review['record'](args)
    elif cmd=='pending':
        print({p:len(review['pending'](p)) for p in ('legacy','independent')})
    elif cmd=='blind-restore':
        blind_restore(*args)
    elif cmd=='record-restore':
        restore_record(args)
