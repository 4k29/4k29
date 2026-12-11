"""Extract auditable sentence pairs and trace PR #147 candidates."""
from collections import defaultdict
from difflib import unified_diff
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT/"PLAN.json").read_text())

def normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))

def grams(text):
    text = normalize(text)
    return {text[index:index+3] for index in range(len(text)-2)}

def similarity(a, b):
    return len(a & b)/max(1, len(a | b))

def visible(raw):
    return re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]",r"\1",raw)


def windows(raw):
    offset = 0
    for line in raw.splitlines(keepends=True):
        previous = None
        for match in re.finditer(r"[^。\n]+。", line):
            original = match[0].lstrip()
            sentence = visible(original)
            if (not 14 <= len(sentence) <= 140
                or re.search(r"[\[\]{}<>|=＊*#'「」『』:：]", sentence)
                or not re.search(r"[ぁ-んァ-ヶ一-龯]", sentence)):
                previous = None
                continue
            start = offset + len(line[:match.end()-len(original)].encode())
            end = start + len(original.encode())
            current = (sentence, start, end)
            if previous is not None:
                yield dict(x=previous[0], y=sentence, x_bytes=list(previous[1:]), y_bytes=[start,end],
                           x_grams=grams(previous[0]), y_grams=grams(sentence))
            previous = current
        offset += len(line.encode())

def materialize(row, version):
    return dict(**{key:value for key,value in row.items() if not key.endswith("_grams")},
                revision=version["revid"], parent_revision=version["parentid"],
                date=version["timestamp"], editor=version.get("user"),
                anonymous=version.get("anon", False), tags=version.get("tags",[]),
                reported_bot_flag=version.get("bot"),
                raw_sha256=version["raw_sha256"])

def load():
    groups = {}
    with gzip.open(ROOT/"REVISIONS.jsonl.gz", "rt") as file:
        receipts = list(map(json.loads, file))
    with gzip.open(ROOT/"TRACE-REVISIONS.jsonl.gz", "rt") as file:
        receipts.extend(map(json.loads,file))
    for receipt in receipts:
        for page in receipt.get("pages", []):
            if page.get("ns") != 0 or "pageid" not in page:
                continue
            key = (receipt["site"],page["pageid"],page["title"])
            versions = groups.setdefault(key,{})
            for rev in page.get("revisions", []):
                if "raw_sha256" in rev:
                    versions[rev["revid"]] = rev
    return receipts, groups

def raw_pair(row, version):
    raw = content(version).encode()
    return [raw[start:end].decode()+"\n" for start,end in (row["x_bytes"],row["y_bytes"])]


def content(version):
    return version["slots"]["main"]["content"]

def main():
    receipts, groups = load()
    matches = []
    seen = set()
    traces = []
    prior_root = ROOT.parent/"prose-multiple-continuations"
    prior = json.loads((prior_root/"CANDIDATES.json").read_text())["candidates"]
    decisions = json.loads((prior_root/"REVIEW.json").read_text())
    selected = [i for i, row in enumerate(prior) if row["identical"] or decisions[i]["semantic_candidate"]]
    parents = 0
    canonical = []
    for (site, page, title), versions in groups.items():
        parsed = {key:list(windows(content(version))) for key,version in versions.items()}
        if versions:
            newest = max(versions.values(), key=lambda version: version["timestamp"])
            canonical.append(((site,page,title),newest,parsed[newest["revid"]][:40]))
        for i in selected:
            if title != prior[i]["a"]["title"]:
                continue
            needles = {f"{arm}_{field}":normalize(prior[i][arm][field]) for arm in "ab" for field in "xy"}
            hits = {key:[] for key in needles}
            for version in versions.values():
                raw = content(version)
                # Strip piped link targets and simple link delimiters for locating
                # leads only. Candidates themselves use raw byte coordinates.
                plain = normalize(visible(raw))
                for key, needle in needles.items():
                    if needle in plain:
                        hits[key].append(version["revid"])
            introductions = {
                key:[revision for revision in found if versions[revision]["parentid"] in versions
                     and versions[revision]["parentid"] not in found] for key,found in hits.items()
            }
            traces.append(dict(prior_index=i, site=site, title=title, page=page, hits=hits,
                               introductions=introductions))
        comparisons = [(versions[new["parentid"]],new,True) for new in versions.values()
                       if new["parentid"] in versions]
        parents += len(comparisons)
        dated = sorted(versions.values(),key=lambda version: version["timestamp"])
        if len(dated)>2:
            comparisons.append((dated[0],dated[-1],False))
        for old,version,is_parent in comparisons:
            older_id = old["revid"]
            old_rows, new_rows = parsed[older_id], parsed[version["revid"]]
            unchanged = {(row["x"],row["y"]) for row in old_rows} & {(row["x"],row["y"]) for row in new_rows}
            for a in old_rows:
                if (a["x"],a["y"]) in unchanged:
                    continue
                for b in new_rows:
                    if (b["x"],b["y"]) in unchanged:
                        continue
                    xsim = similarity(a["x_grams"],b["x_grams"])
                    ysim = similarity(a["y_grams"],b["y_grams"])
                    if xsim < .32 or ysim > .45:
                        continue
                    key = (site,page,a["x"],a["y"],b["x"],b["y"])
                    if key in seen:
                        continue
                    seen.add(key)
                    matches.append(dict(site=site,page=page,title=title,kind="I" if normalize(a["x"])==normalize(b["x"]) else "II",
                                        similarity=xsim,continuation_similarity=ysim, direct_parent=is_parent,
                                        a=materialize(a,old),b=materialize(b,version),
                                        license="CC BY-SA 4.0 (Wikimedia Terms of Use general text license; exceptions require review)",
                                        diff_url=f"https://{site}/w/index.php?diff={version['revid']}&oldid={older_id}",
                                        local_diff=list(unified_diff(raw_pair(a,old),raw_pair(b,version),
                                                                     fromfile=str(older_id),tofile=str(version["revid"])))))
    # Retrieve across articles by trigrams of a title that appears in both
    # contexts. Each article contributes at most 40 windows from one revision.
    index = defaultdict(list)
    for (site,page,title), version, rows in canonical:
        topic = normalize(title.split("/")[-1])
        if len(topic) >= 2:
            for row in rows:
                if topic in normalize(row["x"]):
                    index[topic].append((site,page,title,version,row))
    for (site,page,title), version, rows in canonical:
        for row in rows:
            for topic, neighbors in index.items():
                if topic not in normalize(row["x"]):
                    continue
                for osite,opage,otitle,other,orow in neighbors:
                    if (site,page) == (osite,opage) or (site,page) < (osite,opage):
                        continue
                    xsim = similarity(row["x_grams"],orow["x_grams"])
                    ysim = similarity(row["y_grams"],orow["y_grams"])
                    key = (site,page,osite,opage,row["x"],row["y"],orow["x"],orow["y"])
                    if xsim < .25 or ysim > .40 or key in seen:
                        continue
                    seen.add(key)
                    matches.append(dict(site=site,page=page,title=title,other_site=osite,
                                        other_page=opage,other_title=otitle,kind="II",
                                        similarity=xsim,continuation_similarity=ysim,
                                        a=materialize(row,version),b=materialize(orow,other),
                                        license="CC BY-SA 4.0 general text license; exceptions require review",
                                        cross_article=True))
    matches.sort(key=lambda row:(row["kind"]!="II",-row["similarity"],row["site"],row["page"], row["a"]["revision"], row["a"]["x_bytes"]))
    print(json.dumps(dict(receipts=len(receipts),pages=len(groups),revisions=sum(map(len,groups.values())),
                          true_parent_diffs=parents, prior_traces=traces, candidates=matches),ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
