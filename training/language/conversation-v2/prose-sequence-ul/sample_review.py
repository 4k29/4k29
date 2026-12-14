from blind import *
def mark(folder,name,loops):
    rows=read(root/(name+'.json'))
    tags={}
    for i,(key,v) in enumerate(rows.items()):
        tags[key]=dict(one=False,two=False,topic=False,harmful=i in loops,validEOS=False,invalid=v['invalid'],reason='語片の循環' if i in loops else '語形成または述語・項の不整合で話題の展開が成立せず')
    save(name+'-review.json',tags)
    for arm in 'AB':
        cohort=[]
        for i in range(24):
            j=random.Random(150000+i).randrange(16)
            out=read(folder/f'samples/{arm}-{i}.json.gz')[j]
            key=common.sha((str(i)+str(out['tokens'])).encode())
            cohort.append(tags[key])
        print(name,arm,{k:sum(v[k] for v in cohort) for k in cohort[0] if k!='reason'})
if __name__=='__main__':
    mark(mtp,'prior',{15})
