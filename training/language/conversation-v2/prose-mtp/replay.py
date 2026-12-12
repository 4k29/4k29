from mtp import *
import subprocess

def replay():
    s=r.git_state('B',454)
    assert s['plan_sha']==common.sha((root/'PLAN.json').read_bytes())
    m,h,opt=setup()
    m.load_state_dict(s['model'])
    h.load_state_dict(s['aux'])
    opt.load_state_dict(s['optimizer'])
    torch.set_rng_state(s['rng'])
    row=step(m,h,opt,read(parent/'SCHEDULE.json.gz')[454],455)
    ref=read(root/'LEDGER.json')[454]
    for key in ['L1','L2','norm','delta']:
        assert abs(row[key]-ref[key])<.001
    checksum=hashlib.sha256()
    for slot in opt.state.values():
        for value in slot.values():
            checksum.update(value.numpy().tobytes())
    checksum.update(torch.get_rng_state().numpy().tobytes())
    print(json.dumps(dict(shared=digest(m),aux=digest(h),adam_rng=checksum.hexdigest(),
                          stats={key:row[key] for key in ['L1','L2','norm','delta']})))

if __name__=='__main__':
    if len(sys.argv)>1:
        replay()
    else:
        outputs=[subprocess.check_output([sys.executable,'-B',__file__,'child']) for _ in range(2)]
        assert outputs[0]==outputs[1]
        print(outputs[0].decode())
