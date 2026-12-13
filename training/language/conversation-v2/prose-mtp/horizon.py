from collections import Counter
from mtp import *
pieces=r.tokenizer('A')[1]
counts=Counter()
examples=[]
for item in read(parent/'SCHEDULE.json.gz'):
    for _,_,_,tokens in item['rows']:
        for i in range(1,len(tokens)-1):
            first,second=pieces[tokens[i]],pieces[tokens[i+1]]
            counts['positions']+=1
            counts['bytes']+=len(first+second)
            counts['unicode_starts']+=sum((b&192)!=128 for b in first+second)
            counts['inside_code_point']+=int(bool(second) and second[0]&192==128)
            counts['after_sentence_end']+=int(first.endswith(('。'.encode(),'！'.encode(),'？'.encode())))
            counts['eos']+=int(tokens[i+1]==2)
            if counts['positions']%230000==0:
                examples.append([b''.join(pieces[t] for t in part).decode(errors='replace') for part in
                                [tokens[max(1,i-6):i],tokens[i:i+1],tokens[i+1:i+2],tokens[i+2:i+8]]])
save('HORIZON.json',dict(counts=counts,sample=examples,within_word=[0,5,8,12,13,16,18,20,22,23,24],
                       across_word=[1,2,6,9,10,15,17],other_or_uncertain=[3,4,7,11,14,19,21]))
