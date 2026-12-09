"""Verify the inherited start from pinned Git blobs, without updating it."""
import hashlib
import io
import json
from pathlib import Path
import subprocess

import torch

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
REPO = ROOT.parents[3]
REVISION = "261885f7a48b7f0739750a2be6e804984897854f"

def git_blob(path):
    return subprocess.check_output(
        ["git", "show", f"{REVISION}:{path.relative_to(REPO)}"], cwd=REPO
    )

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parent = BASE / "prose-long-budget"
    directory = parent / "artifacts/A-5476"
    manifest = json.loads(git_blob(directory / "checkpoint.json"))
    stream = io.BytesIO()
    for part in manifest["parts"]:
        data = git_blob(directory / part["path"])
        assert len(data) == part["bytes"] and sha(data) == part["sha"]
        stream.write(data)
    assert stream.tell() == manifest["bytes"] and sha(stream.getbuffer()) == manifest["sha"]
    stream.seek(0)
    state = torch.load(stream, map_location="cpu", weights_only=True)
    assert state["cursor"] == state["optimizer_step"] == 5476
    assert state["plan_sha"] == sha(git_blob(parent / "PLAN.json"))
    assert state["tokenizer_sha"] == sha(git_blob(BASE / "data/tokenizer.json"))
    assert state["config"]["layers"] == 8
    assert sum(tensor.numel() for tensor in state["model"].values()) == 11225280
    opt_steps = {int(slot["step"]) for slot in state["optimizer"]["state"].values()}
    assert opt_steps == {5476}
    print(json.dumps(dict(commit=REVISION, checkpoint_sha=manifest["sha"],
                          checkpoint_bytes=manifest["bytes"], cursor=state["cursor"],
                          adam_step=next(iter(opt_steps)), rng_bytes=state["rng"].numel(),
                          config=state["config"], tokenizer_sha=state["tokenizer_sha"],
                          plan_sha=state["plan_sha"]), indent=2))

if __name__ == "__main__":
    main()
