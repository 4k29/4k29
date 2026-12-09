"""Acquire pinned Japanese Wikipedia lead extracts for candidate review."""
import gzip
import json
import time
import sys
import urllib.parse
import urllib.request

from candidates import ROOT

titles = set()
with gzip.open(ROOT.parent/"modern-corpus/next-foundation/corpus.jsonl.gz", "rt") as records:
    for line in records:
        row = json.loads(line)
        if row["source"] == "jaquad" and row["split"] == "train":
            titles.add(row["title"])
titles = sorted(titles)
for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 0, len(titles), 20):
    query = urllib.parse.urlencode(dict(action="query", format="json", prop="extracts|info",
                                      explaintext=1, exintro=1, exlimit=20, maxlag=5,
                                      titles="|".join(titles[i:i+20])))
    request = urllib.request.Request("https://ja.wikipedia.org/w/api.php?"+query,
                                     headers={"User-Agent":"4k29-corpus-research/1.0 (GitHub 4k29/4k29)"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.load(response)
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503) or attempt == 4:
                raise
            time.sleep(max(20, int(error.headers.get("Retry-After", "20"))))
    time.sleep(2)
    for page in payload["query"]["pages"].values():
        if page.get("ns") == 0 and page.get("extract") and page.get("lastrevid"):
            print(json.dumps(dict(id=f"jawiki:{page['lastrevid']}", title=page["title"],
                                  family="jawiki|"+page["title"], text=page["extract"],
                                  provenance=dict(revision=page["lastrevid"],
                                      url=f"https://ja.wikipedia.org/w/index.php?oldid={page['lastrevid']}",
                                      license="CC BY-SA 4.0")), ensure_ascii=False), flush=True)
