"""Read held training windows back from the source archive and audit their bytes."""
import collections
import gzip
import json
from fractions import Fraction

from weights import ROOT,BASE,OLD,PIECES,load,save,sha,spans

def main():
    archive=BASE/'modern-corpus/next-foundation/corpus.jsonl.gz'
    schedule=load(OLD/'SCHEDULE.json.gz')
    weights=load(ROOT/'WEIGHTS.json')
    wanted=collections.defaultdict(list)
    moved=collections.defaultdict(collections.Counter)
    for step,b in enumerate(schedule,986):
        for (doc,off),ids in zip(b['ids'],b['rows'],strict=True):
            wanted[doc].append((off,ids))
        block=weights.get(str(step))
        if block:
            for k in ('donor','B','C'):
                for row,col in block[k]:
                    doc,off=b['ids'][row]
                    moved[k][doc.split(':')[0]]+=1
    totals=collections.defaultdict(collections.Counter)
    decoded=0
    with gzip.open(archive,'rt') as stream:
        for line in stream:
            row=json.loads(line)
            doc=row['id']
            if doc not in wanted:continue
            ids,text=row['tokens'],row['text']
            assert b''.join(PIECES[i] for i in ids).decode()==text
            for off,seq in wanted.pop(doc):
                assert ids[off:off+len(seq)]==seq
                as_text,_,_=spans(seq)
                assert as_text.encode(errors='surrogateescape')==b''.join(PIECES[i] for i in seq)
                if 2 in seq:assert seq[-1]==2 and off+len(seq)==len(ids)
                decoded += 1
            for c in text:
                if c.isspace():totals[row['source']][f'U+{ord(c):04X}']+=1
    assert not wanted
    data=dict(source_sha=sha(archive),windows_verified=decoded,source_unicode_whitespace_counts=totals,
              changed_target_counts_by_source=moved)
    save(ROOT/'PROVENANCE.json',data)

if __name__=='__main__':main()
