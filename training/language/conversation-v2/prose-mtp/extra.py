from evaluate import *
import statistics as st
from collections import defaultdict
import unicodedata
@torch.inference_mode()
def report():
    results={}
    for k in points:
        rows=read(root/f'B-{k}.json.gz')['rows']
        m,h=load('B',k)
        classes=defaultdict(list)
        masses=[]
        eos=[]
        for i,row in enumerate(rows):
            if i<44:
                aux=row['aux']
                for j,t in enumerate(row['y'][1:]):
                    s=raw([t]).decode(errors='replace')
                    kind='partial' if '�' in s else unicodedata.category(s[0])
                    classes[kind].append([aux[f][j] for f in ('nll','top1','top5')])
                    masses.append(aux['mass'])
            if row['panel']=='caption':
                seq=row['x']+row['y']
                assert seq[-1]!=2
                p=forward(m,h,torch.tensor([seq[:-1]]))[1][0,-1].softmax(-1)
                eos.append([float(p[2]),int(p.argmax())==2])
        results[k]=dict(category={c:[len(v),*map(st.mean,zip(*v))] for c,v in classes.items()},
                        token_mass=list(map(st.mean,zip(*masses))),caption_end=list(map(st.mean,zip(*eos))))
    save('AUX_DETAIL.json',results)
    print(results[5476]['caption_end'],results[5476]['token_mass'])
report()
