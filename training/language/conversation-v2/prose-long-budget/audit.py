"""Inspect per-million source and boundary balance with exact token and byte spans."""
from collections import Counter, defaultdict
import gzip
import json
import math
from study import ROOT, common, inputs, runner

def calc():
    budget,schedule=inputs(False)
    p=common.read(ROOT/'PROVENANCE.json.gz')
    _,pieces,_=runner.tokenizer('A')
    pure={label:{i for i,b in enumerate(pieces) if rx(b)} for label,rx in (
        ('ascii_space',lambda b:b==b' '),('lf',lambda b:b==b'\n'),
        ('ascii_number',lambda b:bool(b) and all(48<=c<=57 for c in b)))}
    seen=defaultdict(list)
    bins=defaultdict(Counter)
    vocab=defaultdict(Counter)
    families=defaultdict(set)
    done=Counter()
    whole=Counter()
    for row in schedule:
        for ident,off,size,tokens in row['rows']:
            assert tokens[0]==1 and len(tokens)<=257 and 2 not in tokens[:-1]
            raw=b''.join(pieces[t] for t in tokens)
            assert len(raw)==size
            seen[ident].append((off,raw,tokens[-1]==2))
            k=whole['targets']//1_000_000
            n=len(tokens)-1
            item=p[ident]
            assert item['source']==row['source']
            v=bins[k]
            v.update(bytes=size,targets=n,eos=tokens[-1]==2,records=int(not off))
            if not off:
                v['sentences']+=item['sentences']
                v['document_bytes']+=item['text_bytes']
            v.update({row['source']:n})
            v.update({row['source']+'_bytes':size})
            for label,ids in pure.items():
                v[label]+=sum(t in ids for t in tokens[1:])
            vocab[k].update(tokens[1:])
            families[k].add(item['family'])
            whole.update(bytes=size,targets=n,eos=tokens[-1]==2)
        assert whole['bytes']==row['cumulative'] and whole['targets']==row['cumulative_targets']
    image=Counter()
    for ident, spans in seen.items():
        end=0
        raw=b''
        for off,piece,eos in sorted(spans):
            assert off==end
            end+=len(piece)
            if eos:
                assert end==p[ident]['text_bytes']
            raw+=piece
        assert end==p[ident]['text_bytes'] and common.sha(raw)==p[ident]['text_sha']
        rec=p[ident]
        if rec['image'] is not None:
            image[rec['image']]+=1
    assert whole['targets']==budget['targets']
    assert whole['bytes']==budget['bytes']
    for k,v in bins.items():
        v.update(families=len(families[k]),vocabulary=len(vocab[k]))
        v['mean_chars_per_sentence_bytes']=v['document_bytes']/max(v['sentences'],1)
        v['top10']=vocab[k].most_common(10)
    out=dict(intervals=bins,totals=whole,independent_body_targets=whole['targets']-whole['eos'],
       caption_images=len(image),caption_annotations=sum(image.values()),max_captions_per_image=max(image.values()),
       caption_image_multiplicity=dict(Counter(image.values())))
    common.save('MIX_AUDIT.json',out)
    print(out['totals'],out['caption_images'],flush=True)

if __name__=='__main__':
    calc()
