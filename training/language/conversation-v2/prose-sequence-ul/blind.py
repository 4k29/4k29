from ul import *
def panel(folder,old):
    rows=read(folder/'DEV.json')
    result={}
    for i in range(24):
        j=random.Random(150000+i).randrange(16)
        for arm in 'AB':
            out=read(folder/f'samples/{arm}-{i}.json.gz')[j]
            key=common.sha((str(i)+str(out['tokens'])).encode())
            result[key]=dict(prompt=rows[i]['prefix'],text=out['text'],stop=out['stop'],invalid='�' in out['text'],i=i,j=j)
    save(old+'.json',dict(sorted(result.items())))
if __name__=='__main__':panel(mtp,'prior')
