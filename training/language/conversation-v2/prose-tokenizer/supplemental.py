"""Score EOS separately and isolate the shared unforced-boundary BPB subset."""
from run import *

@torch.inference_mode()
def main():
    budget,_=inputs()
    final=budget['updates']
    trials={arm:read(ROOT/f'EVAL-{arm}-{final}-independent.json.gz') for arm in 'AB'}
    native={r['id'] for r in trials['A'] if not r['forced']} & {r['id'] for r in trials['B'] if not r['forced']}
    details={}
    for arm in 'AB':
        model,_=restore(arm,git_state(arm,final))
        model.eval()
        enc,pieces,_=tokenizer(arm)
        clean=[r for r in trials[arm] if r['id'] in native]
        total=sum(len(bytes.fromhex(r['gold_bytes'])) for r in clean)
        nll=-sum(sum(r['logp']) for r in clean)
        captions=[]
        for row in read(ROOT/f'EVAL-{arm}-{final}.json.gz'):
            if row['panel']!='caption' or not row['gold_bytes']:
                continue
            x=encode_raw(enc,bytes.fromhex(row['prefix_bytes']+row['gold_bytes']))
            captions.append(dict(id=row['id'], eos_logp=score(model,[1]+x,[2])[0]))
        details[arm]=dict(native_ids=sorted(native), native_bytes=total, native_bpb=nll/(total*math.log(2)),caption_eos=captions)
    save('SUPPLEMENTAL.json',details)

if __name__=='__main__':main()
