"""Check exact same-runner replay and numerical cross-host agreement."""
import json
import math
import subprocess
import sys

for step in (454,1818):
    command=[sys.executable,'shared_tokenizer.py','resume_check.py',str(step),'--measure']
    left,right=[json.loads(subprocess.check_output(command,text=True).splitlines()[-1]) for _ in range(2)]
    assert left==right, (step,left,right)
    for key,retained in left['retained'].items():
        replay=left['replay'][key]
        if isinstance(retained,float):
            assert math.isclose(retained,replay,rel_tol=1e-6,abs_tol=1e-7),(step,key,retained,replay)
        else:
            assert retained==replay,(step,key)
    print(json.dumps(dict(step=step+1,same_host_digest=left['digest'],
        retained_training_host_digest=left['original_digest'],relative_tolerance=1e-6,absolute_tolerance=1e-7)))
