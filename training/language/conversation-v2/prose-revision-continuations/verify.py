"""Reproduce the bounded audit and verify the inherited complete state."""
import hashlib
import json
import os
import subprocess
import sys

from discover import PLAN, ROOT, content, load, visible

def read(file):
    return json.loads((ROOT/file).read_bytes())

def main():
    for path, digest in read("INPUT-SHA256.json").items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest, path
    receipts, groups = load()
    assert receipts[-1]["requests"] <= PLAN["request_budget_including_retries"]
    assert receipts[-1]["fetched_bytes"] <= PLAN["download_limit_bytes"]
    assert len({(r["site"],r["requested_title"]) for r in receipts}) <= PLAN["title_budget"]
    for versions in groups.values():
        for revision in versions.values():
            assert revision["timestamp"][:10] <= "2021-12-31"
            assert hashlib.sha256(content(revision).encode()).hexdigest() == revision["raw_sha256"]
    candidates = read("CANDIDATES.json")["candidates"]
    assert len(candidates) <= PLAN["review_limit"]
    for row in candidates:
        for arm in "ab":
            site = row["site"] if arm=="a" else row.get("other_site",row["site"])
            page = row["page"] if arm=="a" else row.get("other_page",row["page"])
            title = row["title"] if arm=="a" else row.get("other_title",row["title"])
            version = groups[site,page,title][row[arm]["revision"]]
            raw = content(version).encode()
            for key in ("x","y"):
                start,end = row[arm][key+"_bytes"]
                assert visible(raw[start:end].decode()) == row[arm][key]
        if row.get("direct_parent"):
            assert row["b"]["parent_revision"] == row["a"]["revision"]
    for script, output in (("discover.py","CANDIDATES.json"),
                           ("audit.py","AUDIT.json"),
                           ("../prose-multiple-continuations/verify_start.py","START.json")):
        actual = subprocess.check_output([sys.executable,str(ROOT/script)],
                                         env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"))
        assert json.loads(actual) == read(output), output
    ancestry = read("ANCESTRY.json")
    assert [row["number"] for row in ancestry] == list(range(131,148))
    for row in ancestry:
        subprocess.run(["git","merge-base","--is-ancestor",row["head"],"HEAD"], cwd=ROOT, check=True)
    print("Verified provenance coordinates, candidate audit, and start checkpoint.")

if __name__ == "__main__":
    main()
