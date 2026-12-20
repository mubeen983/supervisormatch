"""Dense research embeddings for in-scope works (CS, 2015+, English abstract).

Two encoders, as in the report (section 3.5):
  minilm   sentence-transformers/all-MiniLM-L6-v2  (general sentence encoder, 384-d, fast)
  specter  sentence-transformers/allenai-specter    (citation-informed scientific encoder, 768-d)

Incremental: only works without a stored vector are encoded, so a quarterly snapshot
refresh embeds only new papers. Vectors are stored as float16 shards with an id file.

  python -m supervisormatch.ml.embed --model minilm
"""
import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .. import config

MODELS = {
    "minilm": "sentence-transformers/all-MiniLM-L6-v2",
    "specter": "sentence-transformers/allenai-specter",
}


def store_dir(model: str) -> Path:
    return Path(config.LAKE_DIR) / "gold" / "embeddings" / model


def load_store(model: str):
    """-> (ids: np.ndarray[str], vectors: np.ndarray[float32]) of all stored work vectors."""
    d = store_dir(model)
    ids, vecs = [], []
    for f in sorted(d.glob("part-*.npy")):
        vecs.append(np.load(f, mmap_mode="r"))
        ids.append(pq.read_table(f.with_suffix(".ids.parquet")).column("work_id").to_numpy(zero_copy_only=False))
    if not vecs:
        return np.array([], dtype=object), np.zeros((0, 0), dtype=np.float32)
    return np.concatenate(ids), np.vstack(vecs).astype(np.float32)


def in_scope_works():
    from deltalake import DeltaTable
    t = DeltaTable(f"{config.LAKE_DIR}/silver/works").to_pandas(
        columns=["work_id", "title", "abstract", "in_scope"])
    t = t[t["in_scope"] == True]  # noqa: E712
    return t.drop(columns="in_scope")


def text_of(df: pd.DataFrame) -> list:
    return (df["title"].fillna("") + ". " + df["abstract"].fillna("")).tolist()


def eval_subset_ids(cutoffs=(2020, 2023)):
    """Works the move-prediction benchmark touches: candidates' and cohort students' papers
    in each cutoff's 5-year window. Lets a slow encoder (SPECTER) be compared without
    embedding the whole corpus."""
    from deltalake import DeltaTable
    lake = config.LAKE_DIR
    ids = set()
    for T in cutoffs:
        g = f"{lake}/gold/as_of={T}"
        f = DeltaTable(f"{g}/researcher_features").to_pandas(columns=["author_id", "is_candidate"])
        people = set(f.loc[f["is_candidate"], "author_id"])
        coh = DeltaTable(f"{lake}/gold/eval/cohort_T={T}").to_pandas(columns=["student"])
        people |= set(coh["student"])
        wa = DeltaTable(f"{g}/work_authors").to_pandas(columns=["work_id", "author_id", "year"])
        wa = wa[wa["year"].between(T - 5, T - 1) & wa["author_id"].isin(people)]
        ids |= set(wa["work_id"])
    return ids


def run(model="minilm", batch=64, shard=20000, device=None, limit=None, subset=None):
    import torch
    from sentence_transformers import SentenceTransformer
    device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
    d = store_dir(model)
    d.mkdir(parents=True, exist_ok=True)
    have, _ = load_store(model)
    works = in_scope_works()
    if subset == "eval":
        works = works[works["work_id"].isin(eval_subset_ids())]
    todo = works[~works["work_id"].isin(set(have))]
    if limit:
        todo = todo.head(limit)
    print(f"[embed:{model}] in-scope works {len(works):,}, stored {len(have):,}, to encode {len(todo):,} on {device}",
          flush=True)
    if todo.empty:
        return
    enc = SentenceTransformer(MODELS[model], device=device)
    enc.max_seq_length = 256
    start = len(list(d.glob("part-*.npy")))
    t0 = time.time()
    for k, i in enumerate(range(0, len(todo), shard)):
        chunk = todo.iloc[i:i + shard]
        v = enc.encode(text_of(chunk), batch_size=batch, normalize_embeddings=True, show_progress_bar=False,
                       convert_to_numpy=True)
        name = d / f"part-{start + k:05d}"
        np.save(name.with_suffix(".npy"), v.astype(np.float16))
        pq.write_table(pa.table({"work_id": chunk["work_id"].values}), name.with_suffix(".ids.parquet"))
        done = i + len(chunk)
        print(f"  {done:,}/{len(todo):,}  {done / (time.time() - t0):.0f} works/s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm", choices=list(MODELS))
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--subset", choices=["eval"], help="only works used by the evaluation")
    a = ap.parse_args()
    run(a.model, a.batch, limit=a.limit, subset=a.subset)
