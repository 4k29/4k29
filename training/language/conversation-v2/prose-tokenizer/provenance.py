"""Independent audits of receipts and legacy contrast-set overlap."""
from collections import Counter
import re
from freeze import NORMALIZE,names,match_keys
from common import *

def main():
    data=read(ROOT/'TRAIN.json.gz')
    picks=read(ROOT/'VOCAB_INDEX.json')
    wanted={r['id'] for r in picks}|data.keys()
    raws={}
    text_counts=Counter()
    targets=set()
    for r in read(BASE/'prose-context-fit/CROSSED.json'):
        for side in ('left','right'):
            row=r[side]
            targets.add(NORMALIZE(row.get('title',row['family'])))
    for row in source():
        if row['id'] not in wanted:
            continue
        raw=row['text'].encode()
        raws[row['id']]=dict(source=row['source'], sha=sha(raw),
             provenance=row.get('provenance',row.get('provenance_ref')),
             family=row['family'],license=row.get('license'))
        if row['id'] in data:
            text_counts[row['source']]+=len(raw)
    assert raws.keys()==wanted
    for k,row in data.items():
        assert raws[k]['sha']==row['sha'] and raws[k]['source']==row['source']
    for row in picks:
        assert raws[row['id']]['sha']==row['sha']
    save('SOURCE_RECEIPTS.json.gz',raws)
    pairs=read(BASE/'prose-context-fit/CROSSED.json')
    phrases={}
    for group in pairs:
        for side in ('left','right'):
            row=group[side]
            key=str(group['id'])+':'+side
            for g in match_keys(NORMALIZE(row['x']+row['y'])):
                phrases.setdefault(g,set()).add(key)
    hit=[]
    for key,row in data.items():
        if row['source']=='stair':
            continue
        found=set().union(*(phrases.get(g,set()) for g in match_keys(NORMALIZE(row['text']))))
        if found or names(row)&targets:
            hit.append(dict(training=key,refs=sorted(found),family=row['family']))
    save('PROVENANCE.json',dict(documents=len(data),vocab_documents=len(picks),train_bytes=text_counts,
      crossed_20_char_or_family_hits=hit,inputs={p:sha((ROOT/p).read_bytes()) for p in
            ['../../../dialogue/tokenizer.py','../../round10/word_bpe.py','../prose-depth/REVIEW.json',
             '../family-diversity/JUDGMENTS.json','../modern-corpus/next-foundation/WORD_BOUNDARY_DIAGNOSIS_REVIEW.json']}))

if __name__=='__main__':main()
