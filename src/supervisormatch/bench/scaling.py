"""Scalability benchmark (report section 3.10).

Runs the silver and gold Spark jobs on 10/25/50/100% prefixes of the bronze file order
(each prefix is itself a random sample because files were visited in a seeded random
order), then repeats the 100% run with different shuffle-partition counts. Records wall
time and shuffle volume (from Spark's REST status API) per run.

  python -m supervisormatch.bench.scaling
Results: SERVING_DIR/bench/scaling.json (shown on the Methodology page).
"""
import json
import math
import os
import shutil
import time
import urllib.request
from pathlib import Path

from .. import config

FRACTIONS = (0.10, 0.25, 0.50, 1.0)
PARTITIONS = (16, 64, 200)


def shuffle_bytes(spark):
    """Total shuffle write bytes of all completed stages so far (Spark UI REST API)."""
    try:
        url = spark.sparkContext.uiWebUrl
        app = spark.sparkContext.applicationId
        with urllib.request.urlopen(f"{url}/api/v1/applications/{app}/stages?status=complete", timeout=10) as r:
            return sum(s.get("shuffleWriteBytes", 0) for s in json.load(r))
    except Exception:
        return None


def main():
    from ..lake import gold, silver
    from ..spark import get_spark

    lake = Path(config.LAKE_DIR)
    prog = [json.loads(l) for l in (lake / "_meta" / "bronze_progress.jsonl").read_text().splitlines()]
    prog.sort(key=lambda r: r["seq"])
    bench = lake / "_bench"
    shutil.rmtree(bench, ignore_errors=True)
    (bench / "bronze").mkdir(parents=True)
    os.symlink(lake / "bronze" / "works_snapshot", bench / "bronze" / "works_snapshot")

    default_p = 64
    spark = get_spark("SupervisorMatch-bench", shuffle_partitions=default_p)
    runs = []
    plan = [(f, default_p) for f in FRACTIONS] + [(1.0, p) for p in PARTITIONS if p != default_p]
    for frac, parts in plan:
        k = max(1, math.ceil(frac * len(prog)))
        files = prog[:k]
        max_seq = files[-1]["seq"] + 1
        spark.conf.set("spark.sql.shuffle.partitions", str(parts))
        s0 = shuffle_bytes(spark)
        t = time.time()
        counts = silver.build(spark, lake=str(bench), raw_api="", max_seq=max_seq)
        t_silver = time.time() - t
        t = time.time()
        gmeta = gold.build(spark, lake=str(bench), analytics=True)
        t_gold = time.time() - t
        s1 = shuffle_bytes(spark)
        rec = {"fraction": frac, "partitions": parts, "files": k,
               "input_rows": sum(r["rows_scanned"] for r in files), "bronze_rows": sum(r["rows_kept"] for r in files),
               "silver_works": counts["works"], "silver_authorships": counts["authorships"],
               "researchers": gmeta["researchers"], "silver_s": round(t_silver, 1), "gold_s": round(t_gold, 1),
               "total_s": round(t_silver + t_gold, 1),
               "shuffle_mb": round((s1 - s0) / 1e6, 1) if s0 is not None and s1 is not None else None}
        runs.append(rec)
        print(json.dumps(rec), flush=True)
    out = Path(config.SERVING_DIR) / "bench"
    out.mkdir(parents=True, exist_ok=True)
    (out / "scaling.json").write_text(json.dumps({
        "default_partitions": default_p, "machine": "Apple M1, 8 GB RAM, local[*]", "runs": runs}, indent=2))
    spark.stop()
    shutil.rmtree(bench, ignore_errors=True)


if __name__ == "__main__":
    main()
