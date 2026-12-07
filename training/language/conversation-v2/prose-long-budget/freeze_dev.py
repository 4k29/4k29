"""Freeze the new evaluation panel before fitting or inspecting model outputs."""
from study import ROOT, OLD, common, runner

INDICES=(0,10,14,24,28,31,33,34,63,73,74,77,79,81,85,103,105,109,111,113,123,127,128,131,
         133,141,154,209,218,244,253,262,263,269,274,279,280,285,289,292,299,302,309)

def main():
    pool=common.read(ROOT/'DEV-CANDIDATES.json.gz')
    enc,pieces,_=runner.tokenizer('A')
    data=[]
    for i in INDICES:
        row=dict(pool[i],selection=i)
        raw=row['prefix'].encode()
        gold=row['gold'].encode()
        x,y,_=runner.boundary(enc,raw,gold)
        assert len(gold)<=216 and len(x)+len(y)<=257
        assert raw==b''.join(pieces[i] for i in x) and gold==b''.join(pieces[i] for i in y)
        data.append(row)
    other=[r for r in common.read(OLD/'DEV.json') if r['panel']!='independent']
    common.save('DEV.json',other+data)

if __name__=='__main__':
    main()
