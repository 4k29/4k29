"""Freeze a new blind panel and byte-identical restoration probes."""
import json
import re
import subprocess
import unicodedata

from study import ROOT, BASE, PARENT, DEPTH, MASK, common, runner, spans

def norm(s):
    return ''.join(unicodedata.normalize('NFKC',s).casefold().replace('_',' ').split())

def family(s):
    return norm(s.split('|')[-1].removeprefix('ind:'))

def grams(s,width=20):
    return (s[i:i+width] for i in range(len(s)-width+1))

def main():
    candidates=common.read(PARENT/'DEV-CANDIDATES.json.gz')
    prior=set()
    repo=common.REPO
    base=str(BASE.relative_to(repo))
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only','HEAD',base],cwd=repo).decode().splitlines()
    for path in paths:
        if not path.endswith('/DEV.json') or '/prose-' not in path:
            continue
        location=repo/path
        rows=common.read(location) if location.is_file() else json.loads(subprocess.check_output(
            ['git','show','HEAD:'+path],cwd=repo))
        if isinstance(rows,list):
            prior.update(family(r.get('family') or r.get('title') or r.get('id','')) for r in rows if isinstance(r,dict))
    proven=common.read(PARENT/'PROVENANCE.json.gz')
    forbidden=prior|{family(r['family']) for r in proven.values()}
    forbidden.update(family(r['family']) for r in common.read(BASE/'prose-tokenizer/VOCAB_INDEX.json'))
    examined=[]
    rejected={}
    enc,pieces,_=runner.tokenizer('A')
    span_by_id={}
    for r in candidates:
        text=r['prefix']+r['gold']
        if family(r['family']) in forbidden:
            rejected[r['id']]='historical_family'
            continue
        if re.match(r'^(その|また|さらに|この|しかし|ここ|当時|そして|ただし|一方|なお|彼|それ|前述)',r['prefix']):
            rejected[r['id']]='dependent_prompt'
            continue
        tokens=[1]+enc(text)
        if len(tokens)>256 or len(r['gold'].encode())>216 or len(text)<55 or len(r['prefix'].encode())<35:
            rejected[r['id']]='length'
            continue
        standard=list(spans(tokens,pieces))
        short=[s for s in spans(tokens,pieces,1,3) if len(s[1])>=3]
        if not standard:
            rejected[r['id']]='no_eligible_span'
            continue
        examined.append(dict(r,text_sha=common.sha(text.encode())))
        span_by_id[r['id']]=(tokens,standard,short)
    lookup={}
    for r in examined:
        for g in grams(norm(r['prefix']+r['gold'])):
            lookup.setdefault(g,set()).add(r['id'])
    def check(s,f):
        name=family(f)
        for g in grams(norm(s)):
            if hits:=lookup.get(g):
                for ident in hits:
                    rejected[ident]='shared_20_characters'
        return name
    for row in common.source():
        check(row['text'],row['family'])
    for row in proven.values():
        if row['source']=='wiki202311':
            check(row['text'],row['family'])
    selected=[]
    probes=[]
    seen=set()
    for r in examined:
        if r['id'] in rejected or family(r['family']) in seen:
            continue
        tokens,std,short=span_by_id[r['id']]
        for category,options in (('4-16',std),('1-3',short)):
            if not options:
                continue
            (i,j,l,h),target=min(options,key=lambda s:(abs(s[0][1]-s[0][0]-(8 if category=='4-16' else 3)),s[0]))
            before=tokens[l:i]
            text=b''.join(pieces[t] for t in before).decode()
            boundary=re.search(r'[。！？]',text)
            assert boundary
            offset=len(text[:boundary.end()].encode())
            cut=0
            end_left=0
            for t in before:
                cut+=1
                end_left+=len(pieces[t])
                if end_left>=offset:
                    break
            if end_left!=offset:
                continue
            after=tokens[j:h]
            probes.append(dict(id=r['id'],band=category,kind=(
                'katakana' if re.fullmatch('[ァ-ヺー]+',target) else
                'noun_compound' if re.fullmatch('[一-龯々〆ヵヶ]+',target) else 'mixed_phrase'),
                before=before,lead=before[:cut],local=before[cut:],right=after,target=tokens[i:j],
                target_text=target,coordinates=[i,j,l,h]))
        if not any(p['id']==r['id'] and p['band']=='4-16' for p in probes):
            probes=[p for p in probes if p['id']!=r['id']]
            continue
        seen.add(family(r['family']))
        selected.append(r)
        if len(selected)==48:
            break
    assert len(selected)>=40,len(selected)
    old=[r for r in common.read(PARENT/'DEV.json') if r['panel']!='independent']
    common.save('DEV.json',old+selected)
    common.save('PROBES.json',probes)
    common.save('DEV_AUDIT.json',dict(candidates=len(candidates),considered=len(examined),
        selected=len(selected),probes=len(probes),rejected=rejected,prior_panels=paths and
        [p for p in paths if '/prose-' in p and p.endswith('/DEV.json')],
        checks='Canonical TRAIN incl. captions, PR144 expansion, previous prose DEV family and known vocabulary family index. Normalized 20-char overlap, family and SHA evidence; no exhaustive paraphrase check. Previously acquired unused fixed Japanese Wikipedia snapshots.'))
    print(len(selected),len(probes),flush=True)

if __name__=='__main__':
    main()
