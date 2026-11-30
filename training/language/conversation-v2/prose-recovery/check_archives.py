"""Validate byte strings, mask-aligned diagnostics, and archived replay witnesses."""
from review import *

def main():
    plan,sched=read_inputs()
    full=regular()
    new=load(ROOT/'DEV.json')
    p0=[r for r in full if r['panel']=='signal-holdout'][:plan['regression_probe_first_n']]
    pn=new[:plan['heldout_probe_first_n']]
    for name,fixed in archive_names():
        archive=load(ROOT/f'{name}.json.gz')
        holdout='HELDOUT' in name
        rows=archive if fixed else archive['rows']
        expected=(pn if holdout else p0) if fixed else (new if holdout else full)
        index={r['id']:r for r in expected}
        assert {r['id'] for r in rows}==set(index),name
        assert len(rows)==len(index)*(len(PERTURB) if fixed else 1),name
        for r in rows:
            template=index[r['id']]
            out=r['generated']
            byte_record=ratio['old']['byte_payload'](out,PIECES)
            assert all(r[k]==v for k,v in byte_record.items())
            assert len(out)==len(r['steps'])>0 and len(template['prefix'])+len(out)<=256
            assert r['stop']==('EOS' if out[-1]==2 else 'budget') and 2 not in out[:-1]
            for t,record in zip(out,r['steps'],strict=True):
                assert t==record['top'][0][0]
            if fixed:
                extra=PERTURB[r['condition']]
                assert r['added']==extra and r['prefix']==template['prefix']+extra
                assert r['gold']==template['gold'][:min(32,257-len(template['prefix'])-16)]
                assert len(r['gold'])==len(r['logp'])
                assert (r['collapsed_logp'] is not None)==bool(extra)
            else:
                assert r['gold']==template['gold'] and len(r['ref'])==len(r['gold'])
    for candidate in load(ROOT/'CANDIDATES.json.gz'):
        trace=candidate['trajectory']
        generated=trace['generated']
        assert [row['top'][0][0] for row in trace['steps']]==generated
        assert b''.join(PIECES[t] for t in generated).hex()==trace['rawBytesHex']
        prefix=[]
        for t in generated[:8]:
            if t not in SPACE:break
            prefix.append(t)
        assert prefix==candidate['accepted']
    cases=load(ROOT/'BYTES_AUDIT.json')
    assert len(cases)==224 and all(r['canonical_equal'] and r['suffix_reencode_equal'] for r in cases)
    for arm in ('A','B'):
        witness=load(ROOT/f'RESUME-{arm}.json')
        assert witness['step']==plan['evaluation_steps'][2]+1 and witness['git_only']
        row=json.loads((ROOT/f'{arm}-LEDGER.jsonl').read_text().splitlines()[witness['step']-START-1])
        assert witness['digest']==row['resume_digest']
    assert sum(x['targets'] for x in sched)==400000
    print('Raw-byte, greedy, curve, and cold-resume evidence conforms.')

if __name__=='__main__':main()
