"""Find differing continuations of similar lead sentences in inherited corpora."""
import gzip
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))

def sentences(doc):
    for match in re.finditer(r"[^。\n]+。", doc["text"]):
        text = match.group().lstrip()
        if 16 <= len(text) <= 110:
            yield match.end() - len(text), text

def grams(text):
    return {text[i:i+3] for i in range(len(text)-2)}

def overlap(a, b):
    return len(a & b) / len(a | b)

def windows(doc):
    parts = list(sentences(doc))
    for (offset, x), (y_offset, y) in zip(parts, parts[1:]):
        if doc["text"][offset+len(x):y_offset].strip() or "\n" in doc["text"][offset+len(x):y_offset]:
            continue
        yield (dict(id=doc["id"], title=doc["title"], family=doc["family"],
                    sha256=hashlib.sha256(doc["text"].encode()).hexdigest(),
                    x_offset=len(doc["text"][:offset].encode()),
                    y_offset=len(doc["text"][:y_offset].encode()), x=x, y=y,
                    provenance=doc.get("provenance")),
               grams(normalize(x)), grams(normalize(y)))

def main():
    with gzip.open(ROOT.parent/"prose-long-budget/NEW-CANDIDATES.json.gz", "rt") as file:
        modern = defaultdict(list)
        for doc in json.load(file):
            modern[normalize(doc["title"])].append(doc)
    for path in sorted(ROOT.glob("WIKI-EXTRACTS*.jsonl.gz")):
        with gzip.open(path, "rt") as file:
            for line in file:
                doc = json.loads(line)
                modern[normalize(doc["title"])].append(doc)
    output = []
    shared_titles = set()
    with gzip.open(ROOT.parent/"modern-corpus/next-foundation/corpus.jsonl.gz", "rt") as file:
        for line in file:
            old = json.loads(line)
            if old["source"] != "jaquad" or old["split"] != "train":
                continue
            key = normalize(old["title"])
            if key not in modern:
                continue
            shared_titles.add(key)
            for new in modern[key]:
                for a, ax, ay in windows(old):
                    for b, bx, by in windows(new):
                        similarity = overlap(ax, bx)
                        if similarity >= 0.45 and overlap(ay, by) <= 0.40:
                            output.append(dict(similarity=similarity, identical=normalize(a["x"])==normalize(b["x"]), a=a, b=b))
    output.sort(key=lambda row: (-row["similarity"], row["a"]["id"], row["a"]["x_offset"], row["b"]["id"], row["b"]["x_offset"]))
    print(json.dumps(dict(shared_titles=len(shared_titles), candidates=output), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
