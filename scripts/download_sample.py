"""Download a development sample from the OpenAlex API, written in the same
layout and JSON format as the OpenAlex snapshot (data/raw/works/*.gz), so the
Spark pipeline runs unchanged on the sample and on the full 1.6 TB snapshot.

The sample has three parts:
  1. Computer-science works with at least one Pakistani affiliation.
  2. A random sample of recent global computer-science works (the "destination" side).
  3. Full CS publication histories of the most active Pakistan-linked authors,
     so that moves abroad are visible (needed for the brain-drain analysis).

Usage:
  python scripts/download_sample.py --pk 6000 --global 10000 --authors 1500
Requires a free OpenAlex API key (https://openalex.org/settings/api):
  export OPENALEX_API_KEY=...
Without a key only a tiny shared daily budget is available.
"""
import argparse
import collections
import gzip
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openalex.org/works"
SELECT = ",".join([
    "id", "title", "publication_year", "publication_date", "cited_by_count", "type",
    "language", "abstract_inverted_index", "primary_topic", "topics", "authorships",
])
CS = "primary_topic.field.id:17"

try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()


def get(params, retries=5):
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    url = API + "?" + urllib.parse.urlencode(params, safe=":|,>*")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SupervisorMatch-student-project"})
            with urllib.request.urlopen(req, context=CTX, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # rate limit or transient error
            wait = 2 ** attempt
            print(f"  retry in {wait}s ({e})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"failed: {url}")


def cursor_pages(filt, limit):
    cursor, n = "*", 0
    while cursor and n < limit:
        data = get({"filter": filt, "select": SELECT, "per-page": 200, "cursor": cursor})
        results = data.get("results", [])
        if not results:
            break
        yield results[: limit - n]
        n += len(results)
        cursor = data["meta"].get("next_cursor")
        time.sleep(0.12)


def sample_pages(filt, n, seed=42):
    n = min(n, 10_000)  # API maximum for ?sample=
    for page in range(1, (n + 199) // 200 + 1):
        data = get({"filter": filt, "select": SELECT, "per-page": 200,
                    "sample": n, "seed": seed, "page": page})
        if not data.get("results"):
            break
        yield data["results"]
        time.sleep(0.12)


class Writer:
    def __init__(self, out_dir, per_file=5000):
        self.dir = Path(out_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.per_file, self.seen, self.buf, self.part = per_file, set(), [], 0

    def add(self, works):
        new = 0
        for w in works:
            if w.get("id") and w["id"] not in self.seen:
                self.seen.add(w["id"])
                self.buf.append(w)
                new += 1
        if len(self.buf) >= self.per_file:
            self.flush()
        return new

    def flush(self):
        if not self.buf:
            return
        f = self.dir / f"part_{self.part:03d}.gz"
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            for w in self.buf:
                fh.write(json.dumps(w) + "\n")
        print(f"  wrote {f} ({len(self.buf)} works)")
        self.part, self.buf = self.part + 1, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw/works")
    ap.add_argument("--pk", type=int, default=6000, help="Pakistan-affiliated CS works")
    ap.add_argument("--global", dest="glob", type=int, default=10000, help="random global CS works")
    ap.add_argument("--authors", type=int, default=1500, help="PK authors whose full history to fetch")
    ap.add_argument("--since", type=int, default=2010)
    args = ap.parse_args()

    w = Writer(args.out)
    author_counts = collections.Counter()

    print("1/3 Pakistan-affiliated CS works")
    for page in cursor_pages(f"{CS},authorships.institutions.country_code:pk,publication_year:>{args.since - 1}", args.pk):
        w.add(page)
        for work in page:
            for a in work.get("authorships", []):
                aid = (a.get("author") or {}).get("id")
                if aid and any(i.get("country_code") == "PK" for i in a.get("institutions") or []):
                    author_counts[aid.rsplit("/", 1)[-1]] += 1
    print(f"  {len(w.seen)} works, {len(author_counts)} PK-affiliated authors")

    print("2/3 Random global CS works")
    for page in sample_pages(f"{CS},publication_year:>{args.since - 1}", args.glob):
        w.add(page)
    print(f"  total {len(w.seen)} works")

    print("3/3 Full histories of the most active PK authors")
    top = [a for a, _ in author_counts.most_common(args.authors)]
    for i in range(0, len(top), 50):
        batch = "|".join(top[i:i + 50])
        for page in cursor_pages(f"{CS},author.id:{batch}", 20_000):
            w.add(page)
        print(f"  authors {i + 50}/{len(top)}  total works {len(w.seen)}")
    w.flush()
    print("done")


if __name__ == "__main__":
    main()
