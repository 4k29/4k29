from policy import *
ids=[7,11,14,17,66,81,99,117,130,141,146,159,171,234,260,363]
def main():
    t=time.monotonic();cpu=time.process_time()
    train=read(parent/'TRAIN.json.gz')
    m,o=restore();sig=digest(m);rng=torch.get_rng_state()
    groups=[]
    for j,i in enumerate(ids):
        v=train[i];x=v['x']
        assert raw(x).decode()==v['prefix']
        outputs=rollout(m,x,154000+8*j)
        groups.append(dict(policy=sig,x=x,prompt=v['prefix'],family=v['family'],coord=v['coord'],outputs=outputs))
        print(i,flush=True)
    assert digest(m)==sig and torch.equal(rng,torch.get_rng_state())
    save('PILOT.json.gz',groups)
    save('COST.json',dict(cpu=time.process_time()-cpu,wall=time.monotonic()-t,rssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
if __name__=='__main__':main()
