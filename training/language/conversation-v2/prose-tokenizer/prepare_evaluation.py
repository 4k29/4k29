"""Finalize independent provenance and normalized-source overlap before training."""
from collections import defaultdict
from freeze import *

AUDITED=('diverse-foundation/corpus.jsonl.gz','foundation-absorption-study/corpus.jsonl.gz',
      'mixed-retention-study/corpus.json.gz','mixed-volume-study/corpus.json.gz',
      'pretraining-scale/corpus.jsonl.gz','broad-prose-replay/TRAIN.json','prose-budget-scale/TRAIN.json')

def main():
    enc,pieces,_=tokenizer('A')
    old=[r for p in PANELS for r in read(BASE/p)]
    acquired=read(ROOT/'ACQUIRED.json')
    all_ind=dev(acquired,old,source())
    # First-pass list remains fixed in acquisition order. Historical matches
    # are excluded before any model output is inspected.
    reverse=defaultdict(set)
    amap={NORMALIZE(r['title']):r['id'] for r in all_ind}
    for t in all_ind:
        for k in match_keys(NORMALIZE(t['prefix']+t['gold'])):
            reverse[k].add(t['id'])
    blocked=defaultdict(set)
    sums={}
    for name in AUDITED:
        path=BASE/name
        raw=path.read_bytes()
        sums[name]=sha(raw)
        payload=gzip.decompress(raw) if path.suffix=='.gz' else raw
        if path.name.endswith('jsonl.gz'):
            rows=map(json.loads,payload.splitlines())
        else:
            rows=json.loads(payload)
            if isinstance(rows,dict):
                rows=rows['rows']
        for row in rows:
            hits={amap[key] for key in names(row) if key in amap}
            text=row.get('text','')
            if not text and row.get('tokens'):
                try:text=body(row['tokens'],pieces)
                except (IndexError,UnicodeError):pass
            if text and row.get('source')!='stair':
                for key in match_keys(NORMALIZE(text)):
                    hits.update(reverse.get(key,()))
            for hit in hits:
                blocked[hit].add(name)
    reg=[r for r in read(ROOT/'DEV.json') if r['panel']!='independent']
    extra={r['id']:r for r in read(BASE/'prose-depth/EXTRA_REFERENCES.json')['rows']}
    cap_rows=read(BASE/'modern-corpus/next-foundation/EVALUATION.json')['caption_dev']
    cap={}
    for r in cap_rows:
        key=r.get('id','')
        ids=r.get('tokens')
        if ids and key:cap[key]=body(ids,pieces)
    for row in reg:
        if row['panel']=='extra':
            row['gold']=body(extra[row['id']]['gold'],pieces)
        if row['panel']=='caption' and row['id'] in cap and cap[row['id']].startswith(row['prefix']):
            row['gold']=cap[row['id']][len(row['prefix']):]
    picked=[r for r in all_ind if r['id'] not in blocked]
    save('DEV.json',reg+picked)
    save('HISTORICAL_AUDIT.json',dict(hashes=sums,rejected={k:sorted(v) for k,v in blocked.items()},
        independent=len(picked),known_scope='Seven additional historical archives, current PR105 and previous evaluation titles'))
    print('Independent final:',len(picked),'regular gold:',Counter(r['panel'] for r in reg if r.get('gold')),flush=True)

if __name__=='__main__':main()
