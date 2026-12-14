from analysis import *
def verify(v):
    assert raw(v['tokens']).hex()==v['hex']
    assert raw(v['tokens']).decode(errors='replace')==v['text']
    assert 2 not in v['tokens'][:-1] and (v['stop']=='EOS')==(v['tokens'][-1]==2)
    assert len(v['tokens'])<=160
scores=read(root/'SCORED.json')
assert len(scores)==9
for s in scores:
    d=read(root/f"{s['arm']}-{s['k']}.json.gz")
    assert len(d['rows'])==45 and len(d['caps'])==32 and len(d['dist'])==2756
    assert abs(bp(d['rows'],'gold')-s['bpb'])<1e-8
    for v in d['rows']+d['caps']:verify(v['out'])
for arm in 'AB':
    for i in range(24):
        rows=read(root/f'samples/{arm}-{i}.json.gz')
        assert len(rows)==16
        for out in rows:verify(out)
    for v in read(root/f'recovery-{arm}.json.gz'):verify(v['out'])
for name in ['current','prior']:
    assert read(root/(name+'.json')).keys()==read(root/(name+'-review.json')).keys()
print('Verified saved outputs, raw bytes, dimensions and reference BPB')
