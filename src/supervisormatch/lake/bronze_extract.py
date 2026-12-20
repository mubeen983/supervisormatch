"""Bronze layer: stream OpenAlex snapshot Parquet files from S3 with column pruning
and predicate filtering, and land only Computer Science works.

Why this works on a laptop:
  * Parquet stores every nested leaf column as a separate chunk, so we fetch only the
    ~45% of bytes we use (abstract, a few authorship leaves, references, topic, ids).
  * Files are processed row group by row group, so memory stays around 1-2 GB.
  * Files are visited in a pinned, size-weighted random order (seeded), so any prefix
    of the run is an unbiased random sample of OpenAlex. That makes the 10/25/50/100%
    scaling benchmark a matter of taking the first k% of processed files.
  * The run is resumable: a progress log records every finished file.

On a cluster the same reader runs over all 1,898 files (see notebooks/).

  python -m supervisormatch.lake.bronze_extract --files 250 --workers 3 --hours 4.5
"""
import argparse
import json
import math
import os
import random
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.fs as pafs
import pyarrow.parquet as pq

from .. import config

MANIFEST_URL = "https://openalex.s3.amazonaws.com/data/parquet/works/manifest.json"
CS_FIELD = "https://openalex.org/fields/17"

A = "authorships.list.element."
I = A + "institutions.list.element."
COLUMNS = [
    "id", "doi", "title", "publication_year", "publication_date", "language", "type",
    "cited_by_count", "fwci", "referenced_works_count", "is_retracted",
    "primary_topic.id", "primary_topic.display_name", "primary_topic.score",
    "primary_topic.subfield.id", "primary_topic.subfield.display_name",
    "primary_topic.field.id", "primary_topic.domain.id",
    A + "author.id", A + "author.display_name", A + "author.orcid",
    A + "author_position", A + "is_corresponding",
    I + "id", I + "display_name", I + "country_code", I + "type",
    "referenced_works.list.element",
    "abstract_inverted_index",
]


def load_manifest(cache: Path):
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        import ssl
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ctx = None
        with urllib.request.urlopen(MANIFEST_URL, context=ctx) as r:
            cache.write_bytes(r.read())
    return json.loads(cache.read_text())


def sample_order(files, seed=42):
    """Size-weighted random order (Efraimidis-Spirakis): every *work* has ~equal inclusion odds."""
    rng = random.Random(seed)
    keyed = [(math.log(rng.random()) / max(f["meta"]["record_count"], 1), f) for f in files]
    return [f for _, f in sorted(keyed, key=lambda kv: kv[0], reverse=True)]


def extract_file(url: str, out_dir: str, seq: int):
    s3 = pafs.S3FileSystem(anonymous=True, region="us-east-1",
                           connect_timeout=30, request_timeout=120)
    path = url.replace("s3://", "")
    t0 = time.time()
    pf = pq.ParquetFile(path, filesystem=s3, pre_buffer=True)
    md = pf.metadata
    scanned = kept = bytes_read = 0
    names = {md.row_group(0).column(i).path_in_schema: i for i in range(md.row_group(0).num_columns)}
    wanted_idx = [names[c] for c in COLUMNS if c in names]
    writer = None
    dest = Path(out_dir) / f"seq={seq:05d}.parquet"
    tmp = dest.with_suffix(".tmp")
    for rg in range(md.num_row_groups):
        r = md.row_group(rg)
        bytes_read += sum(r.column(i).total_compressed_size for i in wanted_idx)
        tb = pf.read_row_group(rg, columns=[c for c in COLUMNS if c in names])
        scanned += tb.num_rows
        field = pc.struct_field(pc.struct_field(tb.column("primary_topic"), "field"), "id")
        tb = tb.filter(pc.equal(field, CS_FIELD))
        if tb.num_rows == 0:
            continue
        tb = tb.append_column("source_file", pa.array([url] * tb.num_rows))
        kept += tb.num_rows
        if writer is None:
            writer = pq.ParquetWriter(tmp, tb.schema, compression="zstd")
        writer.write_table(tb.cast(writer.schema) if tb.schema != writer.schema else tb)
    if writer:
        writer.close()
        tmp.rename(dest)
    return {"seq": seq, "url": url, "rows_scanned": scanned, "rows_kept": kept,
            "bytes_read": bytes_read, "file_bytes": int(sum(md.row_group(i).total_byte_size for i in range(md.num_row_groups))),
            "seconds": round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=250)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--hours", type=float, default=4.5, help="stop scheduling new files after this")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    lake = Path(config.LAKE_DIR)
    out = lake / "bronze" / "works_snapshot"
    out.mkdir(parents=True, exist_ok=True)
    man = load_manifest(lake / "_meta" / "snapshot_manifest.json")
    log = lake / "_meta" / "bronze_progress.jsonl"
    done = {json.loads(l)["seq"] for l in log.read_text().splitlines()} if log.exists() else set()
    order = sample_order(man["files"], args.seed)[: args.files]
    todo = [(i, f["url"]) for i, f in enumerate(order) if i not in done]
    (lake / "_meta" / "snapshot_pin.json").write_text(json.dumps({
        "snapshot_date": man.get("date"), "total_files": len(man["files"]),
        "total_records": man["record_count"], "total_bytes": man["content_length"],
        "sample_seed": args.seed, "sample_files": args.files}, indent=2))
    print(f"snapshot {man.get('date')}: {len(todo)} files to go ({len(done)} done)", flush=True)

    deadline = time.time() + args.hours * 3600
    with ProcessPoolExecutor(args.workers) as ex:
        pending, it = {}, iter(todo)
        def submit():
            if time.time() > deadline:
                return
            nxt = next(it, None)
            if nxt:
                pending[ex.submit(extract_file, nxt[1], str(out), nxt[0])] = nxt
        for _ in range(args.workers):
            submit()
        while pending:
            fut = next(as_completed(pending))
            seq, url = pending.pop(fut)
            try:
                res = fut.result()
                with open(log, "a") as fh:
                    fh.write(json.dumps(res) + "\n")
                print(f"[{len(done) + 1}] seq={seq} kept {res['rows_kept']:,}/{res['rows_scanned']:,} "
                      f"in {res['seconds']}s ({res['bytes_read'] / res['seconds'] / 1e6:.1f} MB/s)", flush=True)
                done.add(seq)
            except Exception as e:  # transient network errors: retried on next run
                print(f"seq={seq} failed: {e}", flush=True)
            submit()


if __name__ == "__main__":
    main()
