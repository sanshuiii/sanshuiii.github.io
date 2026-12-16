#!/usr/bin/env python3
"""Fetch total citations, h-index and i10-index from Google Scholar into data/scholar.json.

Run by .github/workflows/scholar.yml once a day; the homepage reads the JSON
in the browser. Standard library only, so the workflow needs no pip install.

Sources, in order:
  1. SerpAPI's Google Scholar Author API, when SERPAPI_KEY is set (the
     workflow passes it from the repo secret). Scholar blocks GitHub's
     servers, so this is what works in the Action.
  2. The Scholar profile page directly (works from a home connection).

The file is rewritten only when the numbers change. If every source fails,
or the numbers drop suspiciously, the script exits non-zero and leaves the
last good data in place.
"""
import datetime
import json
import os
import pathlib
import random
import re
import sys
import time
import urllib.parse
import urllib.request

AUTHOR_ID = "PMKkElwAAAAJ"
PROFILE = f"https://scholar.google.com/citations?user={AUTHOR_ID}&hl=en"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "scholar.json"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def from_serpapi(key):
    """One SerpAPI search per call; daily runs use ~31 of the free monthly quota."""
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode({
        "engine": "google_scholar_author", "author_id": AUTHOR_ID, "hl": "en", "api_key": key})
    data = json.loads(get(url))
    if "error" in data:
        raise RuntimeError(f"SerpAPI error: {data['error']}")
    # cited_by.table is a list of one-key dicts: citations, h_index, i10_index, each {"all": n, "since_YYYY": m}
    table = {}
    for row in data["cited_by"]["table"]:
        table.update(row)
    return table["citations"]["all"], table["h_index"]["all"], table["i10_index"]["all"]


def from_scholar():
    body = get(PROFILE, {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    # Stats table cells, in order: citations (all, since), h-index (all, since), i10 (all, since)
    stats = [int(x) for x in re.findall(r'class="gsc_rsb_std">(\d+)<', body)]
    if len(stats) < 6:
        raise RuntimeError("no stats table in response (probably a CAPTCHA page)")
    return stats[0], stats[2], stats[4]


def fetch_stats():
    key = os.environ.get("SERPAPI_KEY", "").strip()
    sources = ([("SerpAPI", lambda: from_serpapi(key))] if key else []) + [("Scholar", from_scholar)]
    errors = []
    for name, fn in sources:
        for attempt in range(2):
            if attempt:
                time.sleep(15 + random.uniform(0, 10))
            try:
                stats = fn()
                print(f"source: {name}")
                return stats
            except Exception as e:  # noqa: BLE001 - report and try again / next source
                msg = repr(e).replace(key, "***") if key else repr(e)
                print(f"{name} attempt {attempt + 1} failed: {msg}", file=sys.stderr)
                errors.append(f"{name}: {msg}")
    sys.exit("all sources failed; keeping old data")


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
