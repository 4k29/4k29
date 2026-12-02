"""Model-name-hidden review of losslessly saved output, with exact deduplication."""
import random
import re
from common import *

TAGS={'c':'自然なcaption','s':'自然な新規一文','t':'つながる自然な新規二文',
      'k':'入力の話題に沿う内容','n':'不自然な語形成','r':'意味を損なう反復',
      'x':'無関係な話題','q':'意味のある理由・手順・背景の展開','e':'適切なEOS',
      'u':'自然な新規文章なし','v':'不正UTF-8','w':'空または空白・改行のみ','j':'特殊tokenの出力'}

def key(r):
    return sha(json.dumps([r['id'],r['prefix_bytes'],r['rawBytesHex'],r['stop'],
        r['nonEosContainsSpecialTokens']],ensure_ascii=False).encode())[:18]

def automatic(r):
    if not r['strictUtf8']:
        return 'v'
    text=r['text']
    if not text.strip():
        return 'wr' if len(text)>=8 else 'w'
    if any(t<6 and t!=2 for t in r['tokens']):
        return 'j'
    if re.fullmatch(r'[0-9０-９\s.,。、+-]{8,}',text):
        return 'ru'
    return None

def archived():
    for path in sorted(ROOT.glob('EVAL-*.json.gz')):
        yield path,read(path)

def decisions():
    file=ROOT/'REVIEW.json'
    return read(file) if file.exists() else {}

def pending(kind='all'):
    reviewed=decisions()
    result={}
    for path,rows in archived():
        if (kind=='independent' and '-independent' not in path.name) or (kind=='legacy' and '-independent' in path.name):
            continue
        for r in rows:
            k=key(r)
            if k not in reviewed and not automatic(r):
                result[k]=r
    return result

def compact(text):
    text=re.sub(r'([\s\d])\1{4,}',lambda m:f'〈{m[1]!r}×{len(m[0])}〉',text)
    text=re.sub(r'([^〈〉\n]{2,18}?)\1{3,}',lambda m:f'〈{m[1]}×{len(m[0])//len(m[1])}〉',text)
    return text.replace('\n','↵')

def display(kind):
    cases=pending(kind)
    keys=sorted(cases)
    random.Random('tok139|'+kind).shuffle(keys)
    print('Remaining',len(keys))
    for k in keys:
        row=cases[k]
        prefix=bytes.fromhex(row['prefix_bytes']).decode(errors='backslashreplace')
        print(k,row['panel'],row['id'],repr(prefix),compact(row['text']),row['stop'])

def record(args):
    backup=decisions()
    for a in args:
        k,value=a.split(':')
        assert set(value)<=TAGS.keys() and value
        backup[k]=dict(tags=value,basis='モデル名を伏せた単独判定')
    save('REVIEW.json',backup)

def judgments():
    ratings=decisions()
    result={}
    for path,rows in archived():
        data={}
        for r in rows:
            k=key(r)
            label=ratings.get(k)
            if label is None:
                tags=automatic(r)
                assert tags,(path.name,r['id'],k)
                label=dict(tags=tags,basis='書式・厳密UTF-8・数字列の機械判定')
            data[r['id']]=dict(**label,reason='。'.join(TAGS[t] for t in label['tags']))
        result[path.name]=data
    save('CASES.json',result)
    return result

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='blind':display(sys.argv[2])
    elif cmd=='record':record(sys.argv[2:])
    elif cmd=='pending':print({p:len(pending(p)) for p in ('legacy','independent')})
