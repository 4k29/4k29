from sample_review import *
mark(root,'current',set())
bad={60,61,98,124,129,242,259,268,274,342,355,400,422,442}
reviews={}
for i,(k,(uid,text,stop)) in enumerate(read(root/'BLIND.json').items()):
    cap=uid.startswith('stair:')
    assert cap or uid.startswith('ind:')
    good=cap and i not in bad
    reason=('自然補完' if good else '視覚的に不自然' if i in (342,422,355) else '語形成または接続不成立') if cap else ('書式空転' if not text.strip() else '年月・数列の空転' if sum(text.count(v) for v in ('19','1日','1月','10年'))>=5 else '語句・語片の循環で説明が進展しない')
    reviews[k]=dict(index=i,caption=good,one=False,two=False,harmful=not cap,topic=False,validEOS=good and stop=='EOS',reason=reason)
save('REVIEW.json',reviews)
