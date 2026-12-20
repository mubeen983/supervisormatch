"""End-to-end tests: silver, gold, mobility, cohorts, ranker and API on synthetic data.

  PYTHONPATH=src .venv/bin/pytest -q
"""
import gzip
import json

import numpy as np
import pandas as pd
from deltalake import DeltaTable


def delta(lake, path, **kw):
    return DeltaTable(str(lake["dir"] / "lake" / path)).to_pandas(**kw)


def test_abstract_rebuilt_in_word_order(lake):
    raw = json.loads(gzip.open(next((lake["dir"] / "raw" / "works").glob("*.gz")), "rt").readline())
    inv = raw["abstract_inverted_index"]
    expected = " ".join(w for w, _ in sorted(((w, p) for w, ps in inv.items() for p in ps), key=lambda x: x[1]))
    works = delta(lake, "silver/works").set_index("work_id")
    assert works.loc[raw["id"].rsplit("/", 1)[1], "abstract"] == expected


def test_silver_ids_unique_and_scope_flags(lake):
    w = delta(lake, "silver/works")
    assert w["work_id"].is_unique
    assert w["in_scope"].notna().all()
    assert (w.loc[w["in_scope"], "year"] >= 2015).all()


def test_coauthor_edges_undirected_and_unique(lake):
    e = delta(lake, "gold/as_of=2027/coauthor_edges")
    assert (e["a"] < e["b"]).all() and not e.duplicated(["a", "b"]).any()


def test_as_of_tables_never_see_the_future(lake):
    for T in (2020, 2023):
        wa = delta(lake, f"gold/as_of={T}/work_authors")
        assert wa["year"].max() < T


def test_features_in_valid_ranges(lake):
    f = delta(lake, "gold/as_of=2027/researcher_features")
    assert f["early_career_share"].dropna().between(0, 1).all()
    assert (f["h_index"] <= f["n_works"]).all()
    assert f["is_candidate"].any()


def test_cohort_targets_are_new_collaborators(lake):
    T = 2023
    c = delta(lake, f"gold/eval/cohort_T={T}")
    if c.empty:
        return
    edges = delta(lake, f"gold/as_of={T}/coauthor_edges")
    prior = set(zip(edges["a"], edges["b"]))
    for r in c.itertuples():
        for t in r.targets:
            assert (min(r.student, t), max(r.student, t)) not in prior


def test_mobility_detects_planted_moves(lake):
    mv = delta(lake, "gold/mobility/moves")
    out = mv[(mv["from_country"] == "PK") & (mv["to_country"] != "PK") & (mv["to_active"] >= 2)]
    assert len(out) > 10  # the generator plants ~35% of PK authors moving abroad
    assert set(out["to_country"]) <= {"DE", "CA", "AU", "KR", "GB", "US"}


def test_ranker_excludes_coauthors_and_prefers_topic(lake):
    from supervisormatch.ml.ranker import CandidatePool
    pool = CandidatePool(2027, quality_filter=False)
    topics = delta(lake, "gold/as_of=2027/researcher_topics")
    main = topics.sort_values("n_works").groupby("author_id").tail(1).set_index("author_id")["topic_name"]
    from sentence_transformers import SentenceTransformer
    q = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu").encode(
        ["intrusion malware attack encryption firewall threat"], normalize_embeddings=True)[0]
    top, _, _ = pool.rank(q, k=5)
    assert (main.reindex(pool.ids[top]) == "Network Security").mean() >= 0.6
    me = pool.ids[top[0]]
    top2, _, _ = pool.rank(q, k=20, applicant_authors={me})
    assert me not in set(pool.ids[top2])


def test_api_end_to_end(lake):
    from fastapi.testclient import TestClient
    from supervisormatch.serving.api import app
    with TestClient(app) as c:
        assert c.get("/api/stats").status_code == 200
        r = c.post("/api/match", json={"text": "image segmentation detection video", "k": 5}).json()
        assert r["n"] == 5 and all(x["features"]["fit"] > 0 for x in r["results"])
        aid = r["results"][0]["author_id"]
        assert c.get(f"/api/researcher/{aid}").json()["author_name"]
        assert c.get(f"/api/researcher/{aid}/network").json()["nodes"]
        assert c.post("/api/labs", json={"text": "federated privacy"}).json()["labs"]
        m = c.get("/api/mobility/summary?country=PK").json()
        assert m["total_out"] > 0 and m["destinations"]
        assert c.get("/api/search?q=Researcher").json()["researchers"]
