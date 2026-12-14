import gzip,json
from collections import Counter
a=json.load(gzip.open('CANDIDATES.json.gz'))
for u,n in Counter(v['unit'] for v in a if v['idx']).most_common():
    v=next(v for v in a if v['idx'] and v['unit']==u)
    print(repr(u),n,repr(v['out']['text'][:12]))
