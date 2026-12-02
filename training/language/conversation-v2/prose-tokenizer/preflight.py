"""Verify common byte targets and measure the two frozen segmentations."""
from collections import Counter, defaultdict
import time
from common import *

COMPOUNDS = '日本語 世界遺産 平安時代 江戸時代 鉄道駅 日本海 植物園 熱帯魚 工具箱 食用油 伝統工芸 電気機器 経済活動 地域社会 消費者 交通機関 学校教育'.split()
KATAKANA = 'コーヒー コンクリート ポスター コンピュータ プラスチック カメラ ガラス バター トマト ピアノ ギター インターネット ソース チョコレート スープ イタリア フランス アメリカ'.split()
PHRASES = 'このため その後 を用いて ができる ことから ことによって ではなく としている といわれる において によって に対して を使用し がある とされる ことがある'.split()

def decomposition(enc, pieces, text):
    ts=enc(text)
    raw=text.encode()
    assert b''.join(pieces[t] for t in ts)==raw
    boundaries={0}
    pos=0
    for tok in ts:
        pos+=len(pieces[tok])
        boundaries.add(pos)
    return ts,boundaries

def occurrences(raw, needle):
    start=0
    while (found:=raw.find(needle,start))>=0:
        yield found,found+len(needle)
        start=found+len(needle)

def main():
    schedule=read(ROOT/'SCHEDULE.json.gz')
    data=read(ROOT/'TRAIN.json.gz')
    tokens={}
    tok=[tokenizer(a) for a in 'AB']
    by_source=defaultdict(lambda:[0,0,0,0,0,0])
    prior={}
    for batch in schedule:
        assert batch['bytes']==sum(r[2] for r in batch['rows'])
        for key,start,size,a,b in batch['rows']:
            row=data[key]
            raw=row['text'].encode()
            assert start==prior.get(key,0)
            prior[key]=start+size
            frag=raw[start:start+size]
            assert frag.decode()
            src=by_source[row['source']]
            src[0]+=size
            src[1]+=len(frag.decode())
            for i,seq in enumerate((a,b)):
                enc,pieces,_=tok[i]
                assert 1==seq[0] and 0 not in seq and len(seq)<=257
                assert b''.join(pieces[t] for t in seq)==frag
                assert (2 not in seq[1:-1])
                src[2+i]+=len(seq)-1
                src[4+i]+=int(seq[-1]==2)
                tokens.setdefault('AB'[i],Counter()).update(seq[1:])
    assert all(prior[k]==len(r['text'].encode()) for k,r in data.items())
    for field in ('../data/tokenizer.json','TOKENIZER-B.json'):
        spec=read(ROOT/field)
        assert spec['specials']=={'pad':0,'bos':1,'eos':2,'speaker_a':3,'speaker_b':4,'reserved_turn':5}
    for path in ('../x','/tmp/x'):
        try:output(path)
        except ValueError:pass
        else:raise AssertionError(path)
    dev=read(ROOT/'DEV.json')
    examples=[r for r in dev if r['panel']=='independent']
    stats={}
    split={}
    for arm,(enc,pieces,digest) in zip('AB',tok,strict=True):
        for text in ('𠮷🧪\x00\r\n混合éひらがなカタカナ空白　ASCII','\t世界遺産。'):
            decomposition(enc,pieces,text)
        counts=Counter()
        units=defaultdict(Counter)
        start=time.monotonic()
        ts=[]
        samples=[]
        for row in examples:
            t=row['prefix']+row['gold']
            raw=t.encode()
            ids,bounds=decomposition(enc,pieces,t)
            ts.append(ids)
            counts.update(chars=len(t),bytes=len(raw),tokens=len(ids),
                          fallback=sum(6<=x<262 and pieces[x][0]>=128 for x in ids))
            for label,ls in [('compound',COMPOUNDS),('katakana',KATAKANA),('phrase',PHRASES)]:
                for q in ls:
                    for x,y in occurrences(raw,q.encode()):
                        units[label]['occurrences']+=1
                        units[label]['preserved']+=int(x in bounds and y in bounds and all(not x<b<y for b in bounds))
                        units[label]['internal_split']+=int(any(x<u<y for u in bounds))
            samples.append(dict(id=row['id'],text=t,ids=ids,segments=[pieces[i].hex() for i in ids]))
        encode_s=time.monotonic()-start
        start=time.monotonic()
        for ids in ts:
            b''.join(pieces[x] for x in ids).decode()
        decode_s=time.monotonic()-start
        freq=tokens[arm]
        stats[arm]=dict(pieces=len(pieces),special=6,byte_pieces=256,counts=counts,units=dict(units),
            bytes_per_token=counts['bytes']/counts['tokens'],chars_per_token=counts['chars']/counts['tokens'],
            factory_seconds=encode_s,decode_seconds=decode_s, unused=sum(freq[i]==0 for i in range(6,3997)),
            at_most_five=sum(freq[i]<=5 for i in range(6,3997)),sha=digest,
            top_20_share=sum(x[1] for x in freq.most_common(20))/sum(freq.values()))
        split[arm]=samples
    save('SEGMENTS.json.gz',split)
    save('TOKENIZER_AUDIT.json',dict(stats=stats,by_source=by_source,train_frequencies=tokens,
        lexical_audit='Fixed hand-listed unit examples, exact atom and internal split counted over independent Japanese references; occurrences are not exhaustive morphology.'))
    print(stats,by_source,flush=True)

if __name__=='__main__':main()
