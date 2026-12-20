"""Publish gold tables as a read-only serving snapshot (Parquet + FAISS) for the API.

DuckDB queries these files in-process; nothing in the serving path needs Spark.
"""
import datetime
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .. import config
from ..ml.profiles import build_index, gold_dir, read_delta


def _write(df, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path, compression="zstd")


def run(model="minilm"):
    as_of = datetime.date.today().year + 1
    g, lake = gold_dir(as_of), Path(config.LAKE_DIR)
    out = Path(config.SERVING_DIR)

    f = read_delta(g / "researcher_features")
    f["top_topics"] = f["top_topics"].map(lambda t: json.dumps([dict(x) for x in t]) if t is not None else "[]")
    f["works_by_year"] = f["works_by_year"].map(lambda m: json.dumps({int(k): int(v) for k, v in (m or [])})
                                                if m is not None else "{}")
    _write(f, out / "researchers.parquet")
    for name in ("author_institution_year", "researcher_topics", "coauthor_edges", "work_authors", "institution_year", "institution_topics",
                 "topic_trends"):
        _write(read_delta(g / name), out / f"{name}.parquet")
    w = read_delta(lake / "silver" / "works", columns=["work_id", "doi", "title", "abstract", "year", "cited_by_count",
                                                       "fwci", "topic_name", "subfield_name", "in_scope", "n_authors"])
    w["abstract"] = w["abstract"].str.slice(0, 700)
    _write(w, out / "works.parquet")
    del w
    _write(read_delta(lake / "gold" / "mobility" / "author_country_year"), out / "author_country_year.parquet")
    mv = read_delta(lake / "gold" / "mobility" / "moves")
    _write(mv, out / "moves.parquet")

    build_index(as_of, model)

    meta_dir = lake / "_meta"
    stats = {"as_of": as_of, "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
             "researchers": int(len(f)), "candidates": int(f["is_candidate"].sum())}
    pin = meta_dir / "snapshot_pin.json"
    if pin.exists():
        stats["snapshot"] = json.loads(pin.read_text())
    prog = meta_dir / "bronze_progress.jsonl"
    if prog.exists():
        rows = [json.loads(l) for l in prog.read_text().splitlines()]
        stats["bronze"] = {"files": len(rows), "rows_scanned": sum(r["rows_scanned"] for r in rows),
                           "rows_kept": sum(r["rows_kept"] for r in rows),
                           "bytes_read": sum(r["bytes_read"] for r in rows),
                           "file_bytes": sum(r["file_bytes"] for r in rows)}
    counts = {}
    for layer, names in {"silver": ["works", "authorships", "citations", "author_quality"]}.items():
        for n in names:
            import pyarrow as _pa
            from deltalake import DeltaTable
            acts = _pa.table(DeltaTable(str(lake / layer / n)).get_add_actions(flatten=True))
            counts[f"{layer}.{n}"] = int(_pa.compute.sum(acts.column("num_records")).as_py() or 0)
    stats["tables"] = counts
    for extra in ("runs.jsonl",):
        p = meta_dir / extra
        if p.exists():
            stats["pipeline_runs"] = [json.loads(l) for l in p.read_text().splitlines()][-20:]
    (out / "stats.json").write_text(json.dumps(stats, indent=2, default=str))
    print(f"[export] serving snapshot written to {out}", flush=True)
