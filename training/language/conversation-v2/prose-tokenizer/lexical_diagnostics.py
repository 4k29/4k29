"""Supplemental pre-model diagnostics on locked byte coordinates and text."""
from collections import Counter
from statistics import median
from freeze import NORMALIZE, match_keys
from preflight import COMPOUNDS,KATAKANA,PHRASES,decomposition,occurrences
from common import *
import time

def main():
    rows=read(ROOT/'DEV.json')
    data=read(ROOT/'TRAIN.json.gz')
    audit={}
    for labels,C in [('independent',[r for r in rows if r['panel']=='independent']),
                     ('old prose',[r for r in rows if r['panel'] in ('fixed','extra')])]:
        lengths={}
        audit[labels]={}
        texts=[r['prefix']+r['gold'] for r in C]
        for arm in 'AB':
            enc,pieces,_=tokenizer(arm)
            start=time.monotonic()
            for _ in range(3):
                encoded=[enc(t) for t in texts]
            seconds=(time.monotonic()-start)/3
            cases={}
            totals=Counter()
            for r,t,tokens in zip(C,texts,encoded,strict=True):
                raw=t.encode()
                _,boundaries=decomposition(enc,pieces,t)
                type_counts={}
                for label,lexemes in (('compound',COMPOUNDS),('katakana',KATAKANA),('phrase',PHRASES)):
                    c=Counter()
                    for term in lexemes:
                        for lo,hi in occurrences(raw,term.encode()):
                            c['count']+=1
                            c['split']+=int(any(lo<i<hi for i in boundaries))
                            c['single']+=int(lo in boundaries and hi in boundaries and not any(lo<i<hi for i in boundaries))
                    type_counts[label]=c
                longest_whole=len(t)
                if len(tokens)>255:
                    while len(enc(t[:longest_whole]))>255:
                        longest_whole-=1
                cases[r['id']]=dict(length=len(t),used_tokens=len(tokens),units=type_counts,
                    whole_chars_fitting_255=longest_whole)
                totals.update(bytes=len(raw),chars=len(t),tokens=len(tokens))
            audit[labels][arm]=dict(encode_seconds=seconds, totals=totals,cases=cases)
    # Representative long training documents quantify effective context
    # capacity without changing matched model/evaluation windows.
    long=sorted((k for k,row in data.items() if len(row['text'])>=300),key=lambda k:sha(k.encode()))[:96]
    context={}
    for arm in 'AB':
        enc,pieces,_=tokenizer(arm)
        capacity={}
        for k in long:
            raw=b''.join(pieces[t] for t in enc(data[k]['text'])[:256])
            capacity[k]=len(raw.decode('utf8',errors='ignore'))
        context[arm]=dict(cases=capacity,median=median(capacity.values()))
    save('LEXICAL_DIAGNOSTICS.json',dict(context=context,panels=audit))
if __name__=='__main__':main()
