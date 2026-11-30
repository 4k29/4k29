"""Summarize frozen assignments and protected structures without reading model outputs."""
import bisect
import collections
import gzip
import json
import unicodedata

from weights import CORPUS,PIECES,OLD,ROOT,load,save

def categories(text,ids):
    edges=[0]
    names=[]
    for char in text:
        edges.append(edges[-1]+len(char.encode()))
        if char in '\n\r':kind='paragraph_break'
        elif char in '。！？':kind='sentence_end'
        elif char in '「」『』（）()【】《》〈〉“”‘’':kind='quote_or_bracket'
        elif char.isspace():kind='horizontal_whitespace'
        elif unicodedata.category(char).startswith('P'):kind='other_punctuation'
        elif unicodedata.category(char)[0] in 'LMN':kind='lexical'
        else:kind='symbol'
        names.append(kind)
    result=[]
    pos=0
    for t in ids:
        end=pos+len(PIECES[t])
        if t==2:kinds={'EOS_document_end'}
        elif t<6:kinds={'special'}
        else:
            a=bisect.bisect_right(edges,pos)-1
            b=bisect.bisect_left(edges,end)
            kinds=set(names[a:b])
        result.append(kinds)
        pos=end
    return result

def main():
    schedule=load(OLD/'SCHEDULE.json.gz')
    frozen=load(ROOT/'WEIGHTS.json.gz')
    used=collections.defaultdict(list)
    by_window={k:collections.Counter() for k in ('donor','B','C')}
    by_document={k:collections.Counter() for k in by_window}
    for step,b in enumerate(schedule,986):
        block=frozen.get(str(step),{})
        selected=collections.defaultdict(set)
        for k in by_window:
            for row,col in block.get(k,[]):
                key,off=b['ids'][row]
                selected[row].add(col)
                by_window[k][str((col+1)//32*32)]+=1
                by_document[k][str((off+col+1)//256*256)]+=1
        for i,((k,off),seq) in enumerate(zip(b['ids'],b['rows'],strict=True)):
            used[k].append((off,seq,selected[i]))
    shape=collections.defaultdict(collections.Counter)
    with gzip.open(CORPUS,'rt') as in_file:
        for line in in_file:
            row=json.loads(line)
            key=row['id']
            if key not in used:continue
            ids=row['tokens']
            per=categories(row['text'],ids)
            src=row['source']
            for off,seq,changed in used.pop(key):
                for i,_ in enumerate(seq[1:]):
                    kinds=per[off+i+1]
                    if i in changed:assert kinds=={'lexical'}
                    shape[src].update(kinds)
    assert not used
    save(ROOT/'POSITION_AUDIT.json',dict(window_bins_32=by_window,document_bins_256=by_document,
        structure_labels_by_source=shape,structure_counts_overlap_for_mixed_tokens=True))

if __name__=='__main__':main()
