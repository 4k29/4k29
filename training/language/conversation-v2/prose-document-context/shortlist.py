"""Build an actually unused held-out set from rights-checked candidate snapshots."""
import gzip
import json
import re
import subprocess

from acquire import ROOT, PARENT, common, names, NORMALIZE, match_keys
from study import runner

def main():
    groups=common.read(ROOT/'ACQUIRED.json.gz')
    registry={}
    for rows in groups:
        for row in rows:
            registry[row['sha']]=row
    for folder in (PARENT, ROOT.parent/'prose-context-fit'):
        for article in common.read(folder/'ACQUIRED.json'):
            title=article['title']
            for para in article.get('paragraphs', []):
                if re.search(r'[\n\r\[\]「」『』！？]',para):
                    continue
                sentences=[s+'。' for s in para.split('。')[:-1]]
                for a,b,c in zip(sentences,sentences[1:],sentences[2:]):
                    if min(map(len,(a,b,c)))<11 or not 22<=len(a)<=92 or len((b+c).encode())>216:
                        continue
                    digest=common.sha((a+b+c).encode())
                    registry.setdefault(digest,dict(id='ind:'+title,title=title,family=title,panel='independent',
                        prefix=a,gold=b+c,revision=article['revision'],article=article['url'],
                        url=f"https://ja.wikipedia.org/w/index.php?oldid={article['revision']}",
                        attribution=article['url']+'?action=history',license='CC BY-SA 4.0',
                        sha=digest,html_sha=article['sha'],acquisition=folder.name))
    lookup={}
    for k,r in registry.items():
        for gram in match_keys(NORMALIZE(r['prefix']+r['gold'])):
            lookup.setdefault(gram,set()).add(k)
    protected=set()
    rejected=set()
    _,pieces,_=runner.tokenizer('A')
    base='training/language/conversation-v2/'
    git=lambda *args:subprocess.check_output(['git','-C',str(common.REPO),*args])
    prior=[p for p in git('ls-tree','-r','--name-only','HEAD',base).decode().splitlines()
                 if p.endswith(('/DEV.json','/FREE.json','/CROSSED.json')) and ROOT.name not in p]
    def inspect(row):
        if not isinstance(row,dict):
            return
        protected.update(names(row))
        if str(row.get('id','')).startswith('ind:'):
            protected.add(NORMALIZE(row['id'][4:]))
        text=row.get('text','')
        for x,y in (('prefix','gold'),('x','y')):
            a,b=row.get(x),row.get(y)
            if isinstance(a,str) and isinstance(b,str):
                text+=a+b
            if isinstance(a,list) and isinstance(b,list):
                text+=b''.join(pieces[t] for t in a+b).decode('utf8','ignore')
        if isinstance(text,str):
            for gram in match_keys(NORMALIZE(text)):
                rejected.update(lookup.get(gram,()))
        if 'left' in row:
            inspect(row['left'])
            inspect(row['right'])
    for row in common.source():
        inspect(row)
    for p in prior:
        rows=json.loads(git('show',f'HEAD:{p}'))
        for row in rows if isinstance(rows,list) else []:
            inspect(row)
    extras=[]
    for name in ('diverse-foundation/corpus.jsonl.gz','foundation-absorption-study/corpus.jsonl.gz',
                 'prose-budget-scale/TRAIN.json.gz','prose-ratio/TRAIN.json.gz'):
        path=ROOT.parent/name
        if not path.is_file():
            continue
        extras.append(name)
        if name.endswith('.jsonl.gz'):
            with gzip.open(path,'rt') as f:
                for line in f:
                    row=json.loads(line)
                    if row.get('split','train').lower() in ('train','adapt','replay'):
                        inspect(row)
        else:
            data=common.read(path)
            for row in data if isinstance(data,list) else data.values():
                inspect(row)
    good=[r for k,r in registry.items() if k not in rejected and not names(r)&protected]
    common.save('EVAL_AUDIT.json',dict(candidates=len(registry),eligible=len(good),eligible_families=len({r['family'] for r in good}),
        rejected_contiguous=len(rejected),prior_panels=prior,additional_histories=extras,
        scope='Canonical approved TRAIN, named additional training inventories, past DEV/FREE/CROSSED panels. Article/family and normalized 20-character overlap. Semantic fit manually reviewed.'))
    common.save('SHORTLIST.json.gz',good)

if __name__=='__main__':
    main()
