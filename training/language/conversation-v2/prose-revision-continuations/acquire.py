"""Capture fixed MediaWiki revisions under the preregistered budget."""
import gzip
import hashlib
import ipaddress
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "PLAN.json").read_text())
TITLES = json.loads((ROOT / "TITLES.json").read_text())
PRIORITY = ["トレイン・シェッド", "ゲルニカ爆撃", "プリエ", "エアバスA340"]

def redact_ip(revision):
    try:
        ipaddress.ip_address(revision.get("user", ""))
    except ValueError:
        return
    revision["user"] = None
    revision["anonymous_attribution"] = "See the fixed revision history"

def main():
    received = tries = stored = 0
    titles_by_site = TITLES
    dates = PLAN["dates"]
    if sys.argv[1:] == ["--trace"]:
        trace = json.loads((ROOT/"TRACE-PLAN.json").read_text())
        titles_by_site = {"ja.wikipedia.org":trace["titles"]}
        dates = trace["dates"]
        with gzip.open(ROOT/"REVISIONS.jsonl.gz","rt") as file:
            for line in file:
                last = json.loads(line)
                stored += len(line.encode())
        received, tries = last["fetched_bytes"], last["requests"]
    started, cpu = time.monotonic(), time.process_time()
    for site, titles in titles_by_site.items():
        for title in sorted(titles, key=lambda title: title not in PRIORITY):
            for date in dates:
                query = urlencode(dict(action="query", format="json", formatversion=2,
                                       prop="revisions", titles=title, redirects=1,
                                       rvstart=date+"T23:59:59Z", rvlimit=PLAN["revisions_per_query"],
                                       rvslots="main", rvprop="ids|timestamp|user|flags|tags|sha1|content",
                                       maxlag=5))
                record = dict(site=site, requested_title=title, date=date)
                for retry in range(3):
                    remaining = PLAN["download_limit_bytes"] - received
                    if (tries >= PLAN["request_budget_including_retries"] or remaining <= 0
                        or time.monotonic()-started >= PLAN["wall_limit_seconds"]
                        or time.process_time()-cpu >= PLAN["cpu_limit_seconds"]):
                        return
                    tries += 1
                    request = Request(f"https://{site}/w/api.php?{query}",
                                      headers={"User-Agent": "4k29-revision-research/1.0 (https://github.com/4k29)"})
                    try:
                        with urlopen(request, timeout=20) as response:
                            data = response.read(remaining)
                        received += len(data)
                        payload = json.loads(data)
                        if payload.get("error"):
                            record["error"] = payload["error"].get("code")
                            if record["error"] == "maxlag":
                                time.sleep(10)
                                continue
                        record["pages"] = payload.get("query", {}).get("pages", [])
                        for page in record["pages"]:
                            for revision in page.get("revisions", []):
                                redact_ip(revision)
                                body = revision.get("slots", {}).get("main", {}).get("content")
                                if body is not None:
                                    revision["raw_sha256"] = hashlib.sha256(body.encode()).hexdigest()
                        break
                    except (URLError, TimeoutError, ValueError) as error:
                        record["error"] = getattr(error, "code", type(error).__name__)
                        if isinstance(error, HTTPError) and error.code in (429, 503):
                            retry_after = error.headers.get("Retry-After", "")
                            time.sleep(max(20, int(retry_after) if retry_after.isdecimal() else 20))
                        else:
                            time.sleep(3)
                record.update(requests=tries, fetched_bytes=received)
                encoded = json.dumps(record, ensure_ascii=False).encode()+b"\n"
                stored += len(encoded)
                if stored > PLAN["cache_limit_bytes"]:
                    return
                sys.stdout.buffer.write(encoded)
                sys.stdout.buffer.flush()
                time.sleep(PLAN["minimum_request_interval_seconds"])

if __name__ == "__main__":
    main()
