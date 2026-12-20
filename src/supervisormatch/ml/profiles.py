"""Researcher profile vectors and the FAISS index.

v_a = normalise( sum_w  0.5^((as_of-1-year_w)/half_life) * v_w )   over a's in-scope works in [as_of-5, as_of-1]

Built with one sparse (authors x works) matrix product, so it scales to millions of rows.
The serving index is FAISS HNSW (inner product on unit vectors = cosine); evaluation uses
exact search so its numbers are not affected by approximation.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

from .. import config
from .embed import load_store


def gold_dir(as_of: int) -> Path:
    return Path(config.LAKE_DIR) / "gold" / f"as_of={as_of}"


def read_delta(path, columns=None, filters=None):
    from deltalake import DeltaTable
    return DeltaTable(str(path)).to_pandas(columns=columns, filters=filters)


class WorkVectors:
    """All stored work embeddings for one model, addressable by work_id."""

    def __init__(self, model: str):
        self.model = model
        self.ids, self.vecs = load_store(model)
        self.pos = pd.Series(np.arange(len(self.ids)), index=self.ids)

    def rows(self, work_ids):
        p = self.pos.reindex(work_ids).dropna().astype(int).values
        return p


def author_work_matrix(wa: pd.DataFrame, wv: WorkVectors, as_of: int, half_life: float, authors=None):
    """Weighted authors x works sparse matrix restricted to embedded works."""
    wa = wa[wa["year"].between(as_of - 5, as_of - 1)]
    if authors is not None:
        wa = wa[wa["author_id"].isin(authors)]
    wa = wa.assign(row=wv.pos.reindex(wa["work_id"]).values).dropna(subset=["row"])
    a_ids, a_idx = np.unique(wa["author_id"].values, return_inverse=True)
    w = np.power(0.5, (as_of - 1 - wa["year"].values) / half_life)
    m = sparse.csr_matrix((w, (a_idx, wa["row"].astype(int).values)), shape=(len(a_ids), len(wv.ids)))
    return a_ids, m


def profile_vectors(wa: pd.DataFrame, wv: WorkVectors, as_of: int, half_life=None, authors=None):
    half_life = half_life or config.RECENCY_HALF_LIFE
    a_ids, m = author_work_matrix(wa, wv, as_of, half_life, authors)
    v = np.asarray(m @ wv.vecs, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1
    return a_ids, v / n


def build_index(as_of: int, model="minilm"):
    """Candidate-supervisor vectors + FAISS HNSW index for the serving layer."""
    import faiss
    g = gold_dir(as_of)
    feats = read_delta(g / "researcher_features", columns=["author_id", "is_candidate", "flagged"])
    cands = set(feats.loc[feats["is_candidate"], "author_id"])
    wa = read_delta(g / "work_authors", columns=["work_id", "author_id", "year"])
    wv = WorkVectors(model)
    ids, v = profile_vectors(wa, wv, as_of, authors=cands)
    out = Path(config.SERVING_DIR) / "index" / model
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "vectors.npy", v.astype(np.float16))
    pd.DataFrame({"author_id": ids}).to_parquet(out / "ids.parquet", index=False)
    index = faiss.IndexHNSWFlat(v.shape[1], 32, faiss.METRIC_INNER_PRODUCT)
    index.hnsw.efConstruction = 80
    index.add(v)
    faiss.write_index(index, str(out / "hnsw.faiss"))
    (out / "meta.json").write_text(json.dumps({"as_of": as_of, "model": model, "n": int(len(ids)),
                                               "dim": int(v.shape[1])}, indent=2))
    print(f"[index:{model}] {len(ids):,} candidate vectors (dim {v.shape[1]}) -> {out}", flush=True)
