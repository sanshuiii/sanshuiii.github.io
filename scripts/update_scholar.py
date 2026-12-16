#!/usr/bin/env python3
"""Fetch total citations, h-index and i10-index from Google Scholar into data/scholar.json.

Run by .github/workflows/scholar.yml once a day; the homepage reads the JSON
in the browser. Standard library only, so the workflow needs no pip install.

The file is rewritten only when the numbers change. On any failure (blocked
by Scholar, page layout changed, suspicious drop) the script exits non-zero
and leaves the last good data in place.
"""
import datetime
import json
import pathlib
import random
import re
import sys
import time
import urllib.request

PROFILE = "https://scholar.google.com/citations?user=PMKkElwAAAAJ&hl=en"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "scholar.json"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def fetch_stats(attempts=3):
    last = None
    for i in range(attempts):
        if i:
            time.sleep(20 * i + random.uniform(0, 10))
        try:
            req = urllib.request.Request(PROFILE, headers={
                "User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            # Stats table cells, in order: citations (all, since), h-index (all, since), i10 (all, since)
            stats = [int(x) for x in re.findall(r'class="gsc_rsb_std">(\d+)<', body)]
            if len(stats) >= 6:
                return stats[0], stats[2], stats[4]
            last = "no stats table in response (probably a CAPTCHA page)"
        except Exception as e:  # noqa: BLE001 - report and retry anything
            last = repr(e)
        print(f"attempt {i + 1} failed: {last}", file=sys.stderr)
    sys.exit(f"giving up: {last}")


def main():
    citations, h_index, i10_index = fetch_stats()
    old = json.loads(OUT.read_text()) if OUT.exists() else None
    if old:
        if citations < 0.8 * old["citations"]:
            sys.exit(f"suspicious drop {old['citations']} -> {citations}; keeping old data")
        if (old["citations"], old["h_index"], old.get("i10_index")) == (citations, h_index, i10_index):
            print(f"unchanged: {citations} citations, h-index {h_index}, i10-index {i10_index}")
            return
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "citations": citations,
        "h_index": h_index,
        "i10_index": i10_index,
        "updated": datetime.date.today().isoformat(),
    }, indent=1) + "\n")
    print(f"updated: {citations} citations, h-index {h_index}, i10-index {i10_index}")


if __name__ == "__main__":
    main()
