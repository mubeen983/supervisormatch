"""Move-prediction benchmark (report RO3).

Validation cutoff T_val (default 2020) tunes the linear weights and trains the
gradient-boosted re-ranker; the test cutoff T_test (default 2023) is only scored.
Features at each cutoff come from gold tables built as_of=T, so nothing after T leaks in.

Methods
  citations_global     most-cited active researchers (query-independent)
  citations_subfield   most-cited researchers in the student's main subfield
  tfidf                keyword match: TF-IDF cosine of student vs researcher abstracts
  dense_<model>        embedding cosine only
  linear_default       score = w1 cos + w2 A + w3 C + w4 E + extras, hand-set weights
  linear_tuned         same, weights tuned on the validation cutoff
  gbm                  HistGradientBoosting re-ranker trained on the validation cutoff
Each runs with and without the author-quality filter. Metrics: Recall@10, Recall@50, MRR,
nDCG@10, with 95% bootstrap confidence intervals; global cohort and Pakistan-linked subset.
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer

from .. import config
from .profiles import WorkVectors, gold_dir, profile_vectors, read_delta
from .ranker import DEFAULT_WEIGHTS, FEATURES, CandidatePool, retrieval_score

POOL = 1000


def load_cohort(T):
    return read_delta(Path(config.LAKE_DIR) / "gold" / "eval" / f"cohort_T={T}")


def first_hit_rank(ranked_ids, targets):
    for i, a in enumerate(ranked_ids):
        if a in targets:
            return i + 1
    return None


def metrics(ranks, n_targets):
    r = np.array([x if x else np.inf for x in ranks], dtype=float)
    return {"recall@10": float(np.mean(r <= 10)), "recall@50": float(np.mean(r <= 50)),
            "mrr": float(np.mean(np.where(np.isfinite(r), 1 / r, 0))),
            "ndcg@10": float(np.mean(np.where(r <= 10, 1 / np.log2(r + 1), 0)))}


def bootstrap(ranks, B=1000, seed=0):
    rng = np.random.default_rng(seed)
    r = np.array([x if x else np.inf for x in ranks], dtype=float)
    out = {}
    if len(r) == 0:
        return out
    idx = rng.integers(0, len(r), (B, len(r)))
    rs = r[idx]
    for name, f in {"recall@10": lambda x: (x <= 10).mean(1), "mrr": lambda x: np.where(np.isfinite(x), 1 / x, 0).mean(1)}.items():
        v = f(rs)
        out[name] = [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
    return out


class Split:
    """Everything needed to score one cutoff: pool, student vectors, per-student candidate pools."""

    def __init__(self, T, model, quality_filter, wv=None):
        self.T, self.model = T, model
        self.pool = CandidatePool(T, model=model, quality_filter=quality_filter, wv=wv)
        coh = load_cohort(T)
        coh = coh.assign(targets=coh["targets"].map(lambda t: set(t) & set(self.pool.ids)))
        coh = coh[coh["targets"].map(len) > 0]
        if quality_filter:
            q = read_delta(f"{config.LAKE_DIR}/silver/author_quality", columns=["author_id", "flagged"])
            bad = set(q.loc[q["flagged"], "author_id"])
            coh = coh[~coh["student"].isin(bad)]
        # student query vector: recency-weighted mean of pre-T in-scope works (any position)
        s_ids, s_vec = profile_vectors(self.pool.work_authors, self.pool.wv, T, authors=set(coh["student"]))
        self.qvec = dict(zip(s_ids, s_vec))
        self.cohort = coh[coh["student"].isin(self.qvec)].reset_index(drop=True)

    def candidate_matrix(self):
        """Per student: top-POOL candidates by cosine with feature rows and labels."""
        rows = []
        for r in self.cohort.itertuples():
            f, mask = self.pool.features(self.qvec[r.student], cited=r.pre_refs, applicant_authors={r.student})
            fit = np.where(mask, retrieval_score(f), -np.inf)
            top = np.argpartition(-fit, POOL - 1)[:POOL]
            top = top[np.argsort(-fit[top])]
            X = np.column_stack([f[n][top] for n in FEATURES]).astype(np.float32)
            y = np.array([self.pool.ids[i] in r.targets for i in top])
            rows.append((r.student, top, X, y))
        return rows


def rank_from_scores(top, scores, y):
    order = np.argsort(-scores)
    hits = np.where(y[order])[0]
    return int(hits[0]) + 1 if len(hits) else None


def tune_weights(cm, trials=400, seed=1):
    rng = np.random.default_rng(seed)
    best, best_mrr = dict(DEFAULT_WEIGHTS), -1
    for t in range(trials):
        w = dict(DEFAULT_WEIGHTS) if t == 0 else {n: (1.0 if n == "fit" else float(rng.uniform(0, 0.4)))
                                                  for n in FEATURES}
        wv = np.array([w[n] for n in FEATURES], dtype=np.float32)
        ranks = [rank_from_scores(top, X @ wv, y) for _, top, X, y in cm]
        m = metrics(ranks, None)["mrr"]
        if m > best_mrr:
            best, best_mrr = w, m
    return best, best_mrr


def train_gbm(cm):
    X = np.vstack([x for _, _, x, _ in cm])
    y = np.concatenate([y for _, _, _, y in cm])
    if y.sum() < 5:
        return None
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                       class_weight="balanced", random_state=0)
    return m.fit(X, y)


def tfidf_ranks(split, works_text):
    pool, coh, T = split.pool, split.cohort, split.T
    wa = pool.work_authors
    wa = wa[wa["year"].between(T - 5, T - 1)]
    docs_c = wa[wa["author_id"].isin(set(pool.ids))].merge(works_text, on="work_id")
    cdoc = docs_c.groupby("author_id")["text"].apply(" ".join).reindex(pool.ids).fillna("")
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, min_df=2, max_features=200_000)
    C = vec.fit_transform(cdoc.values)
    sw = pool.work_authors[pool.work_authors["author_id"].isin(set(coh["student"]))].merge(works_text, on="work_id")
    sdoc = sw.groupby("author_id")["text"].apply(" ".join)
    ranks = []
    for r in coh.itertuples():
        q = vec.transform([sdoc.get(r.student, "")])
        s = (C @ q.T).toarray().ravel()
        s[pool.index_of.get(r.student, -1)] = -1 if r.student in pool.index_of else s[0]
        ranks.append(first_hit_rank(pool.ids[np.argsort(-s)[:POOL]], r.targets))
    return ranks


def citation_ranks(split, by_subfield):
    pool, coh = split.pool, split.cohort
    f = pool.feats
    cites = f["citations_recent"].fillna(0).values
    main_sub = f["top_topics"].map(lambda t: t[0]["subfield_name"] if t is not None and len(t) else None).values
    topics = read_delta(gold_dir(split.T) / "researcher_topics", columns=["author_id", "subfield_name", "n_works"])
    st = topics[topics["author_id"].isin(set(coh["student"]))].sort_values("n_works").groupby("author_id").tail(1) \
        .set_index("author_id")["subfield_name"]
    glob_order = np.argsort(-cites)
    ranks = []
    for r in coh.itertuples():
        if by_subfield and r.student in st.index:
            ok = np.where(main_sub == st[r.student])[0]
            order = ok[np.argsort(-cites[ok])]
        else:
            order = glob_order
        ranks.append(first_hit_rank(pool.ids[order[:POOL]], r.targets))
    return ranks


def run(T_val=2020, T_test=2023, models=("minilm",)):
    t0 = time.time()
    from deltalake import DeltaTable
    wt = DeltaTable(f"{config.LAKE_DIR}/silver/works").to_pandas(columns=["work_id", "title", "abstract", "in_scope"])
    wt = wt[wt["in_scope"] == True]  # noqa: E712
    works_text = pd.DataFrame({"work_id": wt["work_id"], "text": wt["title"].fillna("") + " " + wt["abstract"].fillna("")})
    del wt
    results, cohort_info = [], {}
    for model in models:
        wv = WorkVectors(model)
        for qf in (True, False):
            val, test = Split(T_val, model, qf, wv), Split(T_test, model, qf, wv)
            cohort_info[f"qf={qf}"] = {"val_students": len(val.cohort), "test_students": len(test.cohort),
                                       "test_pk_students": int(test.cohort["pk"].sum()),
                                       "candidates_test": int(len(test.pool.ids))}
            cm_val, cm_test = val.candidate_matrix(), test.candidate_matrix()
            tuned, val_mrr = tune_weights(cm_val)
            gbm = train_gbm(cm_val)
            methods = {
                f"dense_{model}": lambda X: X[:, 0],
                "linear_default": lambda X: X @ np.array([DEFAULT_WEIGHTS[n] for n in FEATURES], np.float32),
                "linear_tuned": lambda X: X @ np.array([tuned[n] for n in FEATURES], np.float32),
            }
            if gbm is not None:
                methods["gbm"] = lambda X: gbm.predict_proba(X)[:, 1]
            per = {name: [rank_from_scores(top, fn(X), y) for _, top, X, y in cm_test] for name, fn in methods.items()}
            per["pool_upper_bound"] = [1 if y.any() else None for *_, y in cm_test]
            if model == models[0]:
                per["tfidf"] = tfidf_ranks(test, works_text)
                per["citations_global"] = citation_ranks(test, False)
                per["citations_subfield"] = citation_ranks(test, True)
            pk = test.cohort["pk"].values
            for name, ranks in per.items():
                for subset, sel in (("all", np.ones(len(pk), bool)), ("pakistan", pk)):
                    rr = [x for x, s in zip(ranks, sel) if s]
                    if not rr:
                        continue
                    results.append({"method": name, "model": model, "quality_filter": qf, "cohort": subset,
                                    "n": len(rr), **metrics(rr, None), "ci": bootstrap(rr)})
            if qf:
                importances = {}
                if gbm is not None:
                    from sklearn.inspection import permutation_importance
                    Xv = np.vstack([x for _, _, x, _ in cm_test]); yv = np.concatenate([y for *_, y in cm_test])
                    pi = permutation_importance(gbm, Xv, yv, n_repeats=3, random_state=0, scoring="average_precision")
                    importances = dict(zip(FEATURES, map(float, pi.importances_mean)))
                cohort_info["tuned_weights"] = tuned
                cohort_info["val_mrr_tuned"] = val_mrr
                cohort_info["gbm_feature_importance"] = importances
    out = Path(config.SERVING_DIR) / "eval"
    out.mkdir(parents=True, exist_ok=True)
    res = {"T_val": T_val, "T_test": T_test, "pool": POOL, "cohorts": cohort_info, "results": results,
           "seconds": round(time.time() - t0)}
    (out / "results.json").write_text(json.dumps(res, indent=2))
    df = pd.DataFrame(results)
    show = df[(df.cohort == "all") & (df.quality_filter)].sort_values("mrr", ascending=False)
    print(show[["method", "model", "n", "recall@10", "recall@50", "mrr", "ndcg@10"]].to_string(index=False))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--val", type=int, default=2020)
    ap.add_argument("--test", type=int, default=2023)
    ap.add_argument("--models", default="minilm")
    a = ap.parse_args()
    run(a.val, a.test, tuple(a.models.split(",")))
