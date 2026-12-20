"""Export a clean, self-describing copy of all project data for publication.

Delta tables are written as plain Parquet holding only their *latest* version (no stale files
from earlier runs), so anyone can read them with pandas / DuckDB / Spark without Delta Lake.

  .venv/bin/python scripts/export_data_package.py [out_dir]
"""
import shutil
import sys
from pathlib import Path

import pyarrow.parquet as pq
from deltalake import DeltaTable

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".cache" / "supervisormatch-data"


def delta_to_parquet(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    table = DeltaTable(str(src)).to_pyarrow_dataset()
    writer = None
    rows = 0
    for batch in table.to_batches(batch_size=200_000):
        if writer is None:
            writer = pq.ParquetWriter(dst, batch.schema, compression="zstd")
        writer.write_batch(batch)
        rows += batch.num_rows
    if writer:
        writer.close()
    print(f"  {dst.relative_to(OUT)}  {rows:,} rows  {dst.stat().st_size / 1e6:,.0f} MB", flush=True)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    lake = DATA / "lake"
    print("silver ...")
    for t in ["works", "authorships", "citations", "author_quality"]:
        delta_to_parquet(lake / "silver" / t, OUT / "silver" / f"{t}.parquet")
    print("gold ...")
    for cut in ["as_of=2027", "as_of=2023", "as_of=2020"]:
        for t in sorted(p.name for p in (lake / "gold" / cut).iterdir() if (p / "_delta_log").exists()):
            delta_to_parquet(lake / "gold" / cut / t, OUT / "gold" / cut / f"{t}.parquet")
    for t in ["author_country_year", "runs", "moves"]:
        delta_to_parquet(lake / "gold" / "mobility" / t, OUT / "gold" / "mobility" / f"{t}.parquet")
    for c in ["cohort_T=2020", "cohort_T=2023"]:
        delta_to_parquet(lake / "gold" / "eval" / c, OUT / "gold" / "eval" / f"{c}.parquet")
    print("embeddings, serving, raw, metadata ...")
    shutil.copytree(lake / "gold" / "embeddings", OUT / "embeddings")
    shutil.copytree(DATA / "serving", OUT / "serving")
    shutil.copytree(DATA / "raw", OUT / "raw_api_sample")
    shutil.copytree(lake / "_meta", OUT / "meta")
    print("bronze ...")
    shutil.copytree(lake / "bronze" / "works_snapshot", OUT / "bronze" / "works_snapshot")
    total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"done: {OUT}  {total / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
