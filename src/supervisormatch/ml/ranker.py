"""Supervisor ranking: two-stage retrieval + feature re-ranking.

  stage 1  nearest neighbours of the applicant vector among candidate supervisors
           (FAISS HNSW when serving, exact when evaluating)
  stage 2  score(a|q) = w1 cos(v_a, v_q) + w2 A_a + w3 C_a + w4 E_a  (+ optional extras)
           or a gradient-boosted model over the same features (report section 3.8)

Features (all in 0..1; A, C, E, impact are percentile ranks over the candidate pool)
  fit        cosine similarity of applicant and researcher profile vectors
  A          recent activity (papers in the last 5 years)
  C          regional collaboration: distinct recent co-authors based in the chosen region
  E          early-career share: fraction of recent senior-author papers led by early-career first authors
  impact     h-index (dataset-internal)
  recency    still publishing in the last two years
  cites      applicant's references written by this researcher (needs the applicant's papers)
  network    2-hop co-authorship proximity to the applicant (needs the applicant's papers)
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import sparse

from .. import config
from .profiles import WorkVectors, gold_dir, profile_vectors, read_delta

FEATURES = ["fit", "A", "C", "E", "impact", "recency", "cites", "network"]
DEFAULT_WEIGHTS = {"fit": 1.0, "A": 0.10, "C": 0.05, "E": 0.10, "impact": 0.05, "recency": 0.02,
                   "cites": 0.20, "network": 0.10}


def retrieval_score(f):
    """Stage-1 hybrid retrieval: semantic fit, plus people the applicant cites or is close to in the graph."""
    return f["fit"] + 0.5 * f["cites"] + 0.5 * f["network"]


def pct_rank(x: pd.Series) -> np.ndarray:
    return x.fillna(0).rank(pct=True, method="average").values.astype(np.float32)


@dataclass
class CandidatePool:
    as_of: int
    model: str = "minilm"
    region: str = "PK"
    quality_filter: bool = True
    wv: WorkVectors = None
    vectors: np.ndarray = field(default=None, repr=False)

    def __post_init__(self):
        g = gold_dir(self.as_of)
        feats = read_delta(g / "researcher_features")
        self.work_authors = read_delta(g / "work_authors", columns=["work_id", "author_id", "year"])
        self.wv = self.wv or WorkVectors(self.model)
        cands = feats[feats["is_candidate"]]
        if self.quality_filter:
            cands = cands[~cands["flagged"].fillna(False)]
        if self.vectors is None:
            ids, v = profile_vectors(self.work_authors, self.wv, self.as_of, authors=set(cands["author_id"]))
        else:
            ids, v = self.vectors
        self.feats = cands.set_index("author_id").loc[ids].reset_index()
        self.ids = ids
        self.V = v
        self.index_of = pd.Series(np.arange(len(ids)), index=ids)
        f = self.feats
        reg = self.region.lower().replace(" ", "_")
        self.static = {
            "A": pct_rank(f["n_recent"]),
            "C": pct_rank(f.get(f"collab_{reg}_people", pd.Series(0, index=f.index))),
            "E": (f["early_career_share"].fillna(0).values * np.minimum(1, f["n_last_author_recent"].values / 5)).astype(np.float32),
            "impact": pct_rank(f["h_index"]),
            "recency": np.clip(1 - (self.as_of - 1 - f["last_year"].values) / 3, 0, 1).astype(np.float32),
        }
        self._coauthor = None

    # --- applicant-dependent features ---------------------------------------
    def coauthor_graph(self):
        if self._coauthor is None:
            e = read_delta(gold_dir(self.as_of) / "coauthor_edges", columns=["a", "b"])
            ids = pd.Index(pd.unique(np.concatenate([e["a"].values, e["b"].values])))
            ai, bi = ids.get_indexer(e["a"]), ids.get_indexer(e["b"])
            n = len(ids)
            m = sparse.csr_matrix((np.ones(len(e) * 2, np.float32), (np.r_[ai, bi], np.r_[bi, ai])), shape=(n, n))
            self._coauthor = (ids, m)
        return self._coauthor

    def network_feature(self, applicant_authors):
        """Share of the applicant's co-authors who co-authored with the candidate (2-hop)."""
        out = np.zeros(len(self.ids), np.float32)
        if not applicant_authors:
            return out, set()
        ids, m = self.coauthor_graph()
        src = ids.get_indexer(list(applicant_authors))
        src = src[src >= 0]
        if len(src) == 0:
            return out, set()
        direct = set(ids[m[src].indices])  # applicant's co-authors
        co = ids.get_indexer(list(direct))
        co = co[co >= 0]
        if len(co):
            hop2 = np.asarray(m[co].sum(axis=0)).ravel()
            cand_pos = ids.get_indexer(self.ids)
            ok = cand_pos >= 0
            out[ok] = hop2[cand_pos[ok]] / max(len(co), 1)
        return np.clip(out, 0, 1), direct

    def cites_feature(self, cited_work_ids):
        out = np.zeros(len(self.ids), np.float32)
        if cited_work_ids is None or len(cited_work_ids) == 0:
            return out
        wa = self.work_authors[self.work_authors["work_id"].isin(set(cited_work_ids))]
        counts = wa["author_id"].value_counts()
        pos = self.index_of.reindex(counts.index).dropna().astype(int)
        out[pos.values] = np.minimum(1, counts.loc[pos.index].values / 3)
        return out

    # --- scoring -----------------------------------------------------------------
    def features(self, qvec, cited=None, applicant_authors=None, pool=None):
        fit = self.V @ qvec
        net, direct = self.network_feature(applicant_authors)
        f = {"fit": fit, **self.static, "cites": self.cites_feature(cited), "network": net}
        mask = np.ones(len(self.ids), bool)
        if applicant_authors:  # never recommend the applicant or people they already work with
            excl = self.index_of.reindex(list(set(applicant_authors) | direct)).dropna().astype(int)
            mask[excl.values] = False
        return f, mask

    def rank(self, qvec, weights=None, cited=None, applicant_authors=None, k=10, pool=500, model=None,
             allowed=None):
        f, mask = self.features(qvec, cited, applicant_authors)
        if allowed is not None:
            mask &= allowed
        fit = np.where(mask, retrieval_score(f), -np.inf)
        pool = min(pool, int(mask.sum()))
        if pool <= 0:
            return np.array([], int), np.array([]), {}
        top = np.argpartition(-fit, pool - 1)[:pool]
        X = np.column_stack([f[n][top] for n in FEATURES])
        if model is not None:
            s = model.predict_proba(X)[:, 1]
        else:
            w = weights or DEFAULT_WEIGHTS
            s = X @ np.array([w.get(n, 0) for n in FEATURES], dtype=np.float32)
        order = np.argsort(-s)[:k]
        return top[order], s[order], {n: X[order, i] for i, n in enumerate(FEATURES)}
