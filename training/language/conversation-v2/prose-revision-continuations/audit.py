"""Measure potential intervention size and overlaps of semantically viable pairs."""
from collections import defaultdict
import gzip
import json
import re
import sys

from discover import ROOT, normalize
BASE = ROOT.parent
sys.path.insert(0,str(BASE))
from new_tokenizer import Encoder

def family(label):
    return normalize(label.split("|",1)[-1]).replace("_","")

def main():
    candidates = json.loads((ROOT/"CANDIDATES.json").read_text())["candidates"]
    review = json.loads((ROOT/"REVIEW.json").read_text())
    assert [row["id"] for row in review] == list(range(len(candidates)))
    model_tokenizer = json.loads((BASE/"data/tokenizer.json").read_text())
    encode = Encoder(model_tokenizer)
    with gzip.open(BASE/"prose-long-budget/PROVENANCE.json.gz","rt") as file:
        manifest = json.load(file)
    manifest_families = {family(row["family"]) for row in manifest.values() if row.get("family")}
    keys = defaultdict(set)
    reviewed = {}
    for verdict, row in zip(review,candidates):
        if "common" not in verdict:
            continue
        number, common = verdict["id"],verdict["common"]
        opposite = "b" if common=="a" else "a"
        lengths = {side:{part:len(encode(row[side][part])) for part in ("x","y")} for side in "ab"}
        assert max(lengths[side]["x"] for side in "ab")+max(lengths[side]["y"] for side in "ab")+1<=256
        for side in "ab":
            for part in ("x","y"):
                normalized = normalize(row[side][part])
                for start in range(len(normalized)-19):
                    keys[normalized[start:start+20]].add((number,side,part))
        reviewed[number] = dict(kind=row["kind"],title=row["title"],source=row["site"],common=common,
                                tokens=lengths,changed_teacher_tokens=lengths[opposite]["y"] if row["kind"]=="II" else 0,
                                prior_train_family_title=family(row["title"]) in manifest_families,
                                admitted=False)
    # Match normalized 20-character spans of the candidates against the
    # source rows with IDs listed in the inherited training manifest.
    prefix = defaultdict(dict)
    for key, indices in keys.items():
        prefix[key[:5]][key] = indices
    prefixes = re.compile("(?=("+"|".join(map(re.escape,sorted(prefix)))+"))")
    matched = defaultdict(set)
    scanned = 0
    def inspect(doc):
        nonlocal scanned
        if doc.get("id") not in manifest or doc.get("source")=="stair" or not doc.get("text"):
            return
        scanned += 1
        normalized = normalize(doc["text"])
        for occurrence in prefixes.finditer(normalized):
            for location in prefix[occurrence[1]].get(normalized[occurrence.start():occurrence.start()+20], ()):
                matched[location].add(doc["id"])
    with gzip.open(BASE/"modern-corpus/next-foundation/corpus.jsonl.gz","rt") as file:
        for doc in map(json.loads,file):
            inspect(doc)
    with gzip.open(BASE/"prose-long-budget/NEW-CANDIDATES.json.gz","rt") as file:
        for doc in json.load(file):
            inspect(doc)
    dev = defaultdict(set)
    dev_count = 0
    for study in ("prose-long-budget","prose-depth-6m","prose-span-infilling"):
        for case in json.loads((BASE/study/"DEV.json").read_text()):
            dev_count += 1
            for normalized in (normalize(case.get("prefix", "")),normalize(case.get("gold", ""))):
                for occurrence in prefixes.finditer(normalized):
                    for location in prefix[occurrence[1]].get(normalized[occurrence.start():occurrence.start()+20], ()):
                        dev[location].add(f"{study}:{case['id']}")
    for number, row in reviewed.items():
        row["start_source_row_matches"] = {f"{side}_{part}":sorted(matched[number,side,part])
                                           for side in "ab" for part in ("x","y")}
        row["known_dev_matches"] = sorted(set().union(*(dev[number,side,part] for side in "ab" for part in ("x","y"))))
    print(json.dumps(dict(pr144_non_stair_source_rows_scanned=scanned,known_dev_rows_scanned=dev_count,
                          semantic=reviewed,
                          adopted_train_groups=0,adopted_dev_groups=0,
                          adopted_changed_positions=0,optimizer_steps={"A":0,"B":0},
                          reason="The precommitted TRAIN and independent paired DEV floors cannot be reached from the semantic shortlist. No training or evaluation split was frozen."),
                     ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
