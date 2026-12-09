"""Check the frozen audit and replay it without changing tracked files."""
import json
import os
from pathlib import Path
import subprocess
import sys

from verify_start import ROOT, sha

def main():
    plan = json.loads((ROOT/"PLAN.json").read_text())
    assert plan["frozen_training_budget"] is None and plan["optimizer_updates"] == 0
    for relative_path, digest in plan["sha256"].items():
        assert sha((ROOT/relative_path).read_bytes()) == digest, relative_path
    for script, evidence in [("candidates.py","CANDIDATES.json"),
                             ("review.py","REVIEW.json"), ("verify_start.py","START.json")]:
        result = subprocess.check_output([sys.executable, str(ROOT/script)],
                                         env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        assert json.loads(result) == json.loads((ROOT/evidence).read_bytes()), evidence
    ancestry = json.loads((ROOT/"ANCESTRY.json").read_bytes())
    assert [row["number"] for row in ancestry] == list(range(131,147))
    for row in ancestry:
        subprocess.run(["git","merge-base","--is-ancestor",row["head"],"HEAD"], cwd=ROOT, check=True)
    print("Verified candidate audit, inherited checkpoint, and ancestry.")

if __name__ == "__main__":
    main()
