"""Select one deterministic inspection example per source, length, and phrase type."""
import re
from study import ROOT, common, inputs, runner

def sample():
    _,batches,spans=inputs(False)
    _,pieces,_=runner.tokenizer('A')
    selected={}
    for k,(batch,records) in enumerate(zip(batches,spans,strict=True),1):
        for r,i,j,l,h in records:
            doc,offset,_,row=batch['rows'][r]
            left,target,right=(b''.join(pieces[t] for t in s).decode() for s in (row[l:i],row[i:j],row[j:h]))
            sentence=(left+target+right).split('。',1)[-1]
            band='short' if len(sentence)<=60 else 'long'
            kind='kanji' if re.fullmatch(r'[一-龯々]+',target) else 'katakana' if re.fullmatch('[ァ-ヺー]+',target) else 'mixed'
            key=f"{batch['source']}:{band}:{kind}"
            order=common.sha(f'{doc}|{offset}|{i}|{j}'.encode())
            if key not in selected or order<selected[key]['order']:
                selected[key]=dict(order=order,step=k,window_row=r,doc=doc,window_byte=offset,
                    target_range=[i,j],left=left,target=target,right=right)
    common.save('STRATIFIED_SAMPLE.json',selected)

if __name__=='__main__':
    sample()
