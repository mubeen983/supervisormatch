"""SupervisorMatch API (FastAPI). The only data gateway for the web frontend.

  PYTHONPATH=src uvicorn supervisormatch.serving.api:app --port 8000
"""
import os

# PyTorch and FAISS each ship an OpenMP runtime; load torch first and allow the duplicate.
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
import torch  # noqa: E402,F401  (must be imported before faiss)

import functools  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from pathlib import Path
from typing import Optional

import duckdb
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .. import config
from ..ml.ranker import FEATURES, retrieval_score

S = Path(config.SERVING_DIR)
app = FastAPI(title="SupervisorMatch API", version="2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

TABLES = ["author_institution_year", "researchers", "researcher_topics", "coauthor_edges", "work_authors", "works", "institution_year",
          "institution_topics", "topic_trends", "author_country_year", "moves"]
MOB = ["country_flows", "pk_institution_flows", "pk_career_stage", "pk_subfields", "pk_status", "pk_movers"]

PRESETS = {
    "balanced": {"fit": 1.0, "A": 0.10, "C": 0.05, "E": 0.10, "impact": 0.05, "recency": 0.02, "cites": 0.20, "network": 0.10},
    "topic": {"fit": 1.0, "A": 0.0, "C": 0.0, "E": 0.0, "impact": 0.0, "recency": 0.0, "cites": 0.0, "network": 0.0},
    "mentorship": {"fit": 1.0, "A": 0.10, "C": 0.05, "E": 0.35, "impact": 0.0, "recency": 0.05, "cites": 0.1, "network": 0.05},
    "pakistan": {"fit": 1.0, "A": 0.10, "C": 0.30, "E": 0.15, "impact": 0.0, "recency": 0.02, "cites": 0.1, "network": 0.1},
    "established": {"fit": 1.0, "A": 0.15, "C": 0.0, "E": 0.05, "impact": 0.30, "recency": 0.02, "cites": 0.1, "network": 0.05},
}
EVAL_WEIGHTS = S / "eval" / "results.json"


@functools.lru_cache(1)
def db():
    con = duckdb.connect()
    for t in TABLES:
        if (S / f"{t}.parquet").exists():
            con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{S / f'{t}.parquet'}')")
    for t in MOB:
        if (S / "mobility" / f"{t}.parquet").exists():
            con.execute(f"CREATE VIEW mob_{t} AS SELECT * FROM read_parquet('{S / 'mobility' / f'{t}.parquet'}')")
    return con


def q(sql, params=None) -> pd.DataFrame:
    return db().cursor().execute(sql, params or []).df()


def num(x, default=0.0):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return default
    return default if x != x or x in (float("inf"), float("-inf")) else x


def records(df: pd.DataFrame):
    return json.loads(df.to_json(orient="records", date_format="iso"))


@functools.lru_cache(1)
def index():
    import faiss
    d = S / "index" / "minilm"
    ids = pd.read_parquet(d / "ids.parquet")["author_id"].values
    V = np.load(d / "vectors.npy").astype(np.float32)
    hnsw = faiss.read_index(str(d / "hnsw.faiss"))
    hnsw.hnsw.efSearch = 256
    feats = q("SELECT * FROM researchers").set_index("author_id").loc[ids].reset_index()
    from ..ml.ranker import pct_rank
    f = feats
    static = {
        "A": pct_rank(f["n_recent"]),
        "E": (f["early_career_share"].fillna(0).values * np.minimum(1, f["n_last_author_recent"].values / 5)).astype(np.float32),
        "impact": pct_rank(f["h_index"]),
        "recency": np.clip(1 - (json.loads((d / "meta.json").read_text())["as_of"] - 1 - f["last_year"].values) / 3, 0, 1),
    }
    regions = {r: pct_rank(f.get(f"collab_{r.lower().replace(' ', '_')}_people", pd.Series(0, index=f.index)))
               for r in config.REGIONS}
    return {"ids": ids, "V": V, "hnsw": hnsw, "feats": feats, "static": static, "regions": regions,
            "pos": pd.Series(np.arange(len(ids)), index=ids)}


@functools.lru_cache(1)
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")


@functools.lru_cache(1)
def work_vectors():
    from ..ml.profiles import WorkVectors
    return WorkVectors("minilm")


def resolve_author(ident: str) -> Optional[str]:
    ident = ident.strip()
    m = re.search(r"(A\d{6,})", ident, re.I)
    if m:
        return m.group(1).upper()
    return None


@app.on_event("startup")
def warm():
    encoder().encode(["warm up"])  # torch first, then FAISS
    index()


# ---------------------------------------------------------------------------- basics
@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/stats")
def stats():
    s = json.loads((S / "stats.json").read_text())
    s["countries"] = int(q("SELECT count(DISTINCT cur_country) n FROM researchers")["n"][0])
    s["institutions"] = int(q("SELECT count(DISTINCT inst_id) n FROM institution_year")["n"][0])
    s["works"] = int(q("SELECT count(*) n FROM works")["n"][0])
    s["in_scope_works"] = int(q("SELECT count(*) n FROM works WHERE in_scope")["n"][0])
    return s


@app.get("/api/search")
def search(q_: str = Query(..., alias="q", min_length=2), limit: int = 8):
    like = f"%{q_.lower()}%"
    people = q("""SELECT author_id id, author_name name, cur_inst_name inst, cur_country country, n_recent
                  FROM researchers WHERE lower(author_name) LIKE ? ORDER BY is_candidate DESC, n_recent DESC LIMIT ?""",
               [like, limit])
    inst = q("""SELECT inst_id id, any_value(inst_name) name, any_value(country) country, sum(researchers) researchers
                FROM institution_year WHERE lower(inst_name) LIKE ? AND year >= 2020
                GROUP BY inst_id ORDER BY researchers DESC LIMIT ?""", [like, limit])
    return {"researchers": records(people), "institutions": records(inst)}


@app.get("/api/meta/countries")
def countries():
    return records(q("""SELECT cur_country code, count(*) candidates FROM researchers
                        WHERE is_candidate AND cur_country IS NOT NULL GROUP BY 1 ORDER BY 2 DESC"""))


# ---------------------------------------------------------------------------- matching
class MatchRequest(BaseModel):
    text: str = ""
    author: Optional[str] = Field(None, description="Your OpenAlex author id (A...) to use your own papers")
    countries: list[str] = []
    exclude_countries: list[str] = []
    region: str = "PK"
    preset: str = "balanced"
    weights: Optional[dict] = None
    min_recent: int = 2
    early_career_friendly: bool = False
    k: int = 25


def applicant(req: MatchRequest):
    """Applicant vector from free text and/or their own OpenAlex profile (+ refs, co-authors)."""
    vecs, cited, me = [], [], set()
    if req.text.strip():
        vecs.append(encoder().encode([req.text], normalize_embeddings=True)[0])
    if req.author:
        aid = resolve_author(req.author)
        if not aid:
            raise HTTPException(400, "Enter an OpenAlex author id such as A5023888391")
        me = {aid}
        wids = q("SELECT work_id, year FROM work_authors WHERE author_id = ?", [aid])
        if wids.empty:
            raise HTTPException(404, f"No papers for {aid} in this dataset")
        wv = work_vectors()
        rows = wv.pos.reindex(wids["work_id"]).dropna().astype(int).values
        if len(rows):
            years = wids.set_index("work_id").loc[wv.ids[rows], "year"].values
            w = np.power(0.5, (years.max() - years) / config.RECENCY_HALF_LIFE)
            v = (wv.vecs[rows] * w[:, None]).sum(0)
            vecs.append(v / np.linalg.norm(v))
        cited = []  # references are not in the serving snapshot; network + similarity still apply
    if not vecs:
        raise HTTPException(400, "Describe your interests or give your OpenAlex author id")
    v = np.mean(vecs, axis=0)
    return (v / np.linalg.norm(v)).astype(np.float32), cited, me


def network_scores(ix, me):
    out = np.zeros(len(ix["ids"]), np.float32)
    excl = set()
    if not me:
        return out, excl
    aid = next(iter(me))
    co = q("SELECT CASE WHEN a = ? THEN b ELSE a END co FROM coauthor_edges WHERE a = ? OR b = ?", [aid, aid, aid])["co"]
    excl = set(co) | me
    if len(co):
        hop = q("""SELECT CASE WHEN a IN (SELECT unnest(?)) THEN b ELSE a END cand, count(*) n FROM coauthor_edges
                   WHERE a IN (SELECT unnest(?)) OR b IN (SELECT unnest(?)) GROUP BY 1""", [list(co)] * 3)
        pos = ix["pos"].reindex(hop["cand"]).values
        ok = ~np.isnan(pos)
        out[pos[ok].astype(int)] = np.minimum(1, hop["n"].values[ok] / max(len(co), 1))
    return out, excl


def evidence(author_ids, qvec, per=3):
    """The researcher's papers closest to the applicant's interests (why they matched)."""
    if not len(author_ids):
        return {}
    wa = q("""SELECT wa.author_id, w.work_id, w.title, w.year, w.doi, w.cited_by_count FROM work_authors wa
              JOIN works w USING (work_id) WHERE wa.author_id IN (SELECT unnest(?)) AND w.in_scope AND w.year >= 2018""",
           [list(author_ids)])
    wv = work_vectors()
    wa["row"] = wv.pos.reindex(wa["work_id"]).values
    wa = wa.dropna(subset=["row"])
    wa["sim"] = wv.vecs[wa["row"].astype(int).values] @ qvec if len(wa) else []
    out = {}
    for aid, g in wa.sort_values("sim", ascending=False).groupby("author_id"):
        out[aid] = records(g.head(per)[["work_id", "title", "year", "doi", "cited_by_count", "sim"]])
    return out


def run_match(req: MatchRequest, k=None):
    ix = index()
    qvec, cited, me = applicant(req)
    w = dict(PRESETS.get(req.preset, PRESETS["balanced"]))
    if req.weights:
        w.update({k_: float(v) for k_, v in req.weights.items() if k_ in FEATURES})
    f = ix["feats"]
    net, excl = network_scores(ix, me)
    feats = {"fit": ix["V"] @ qvec, **ix["static"], "C": ix["regions"].get(req.region, ix["regions"]["PK"]),
             "cites": np.zeros(len(ix["ids"]), np.float32), "network": net}
    mask = (f["n_recent"].values >= req.min_recent)
    if req.countries:
        mask &= f["cur_country"].isin(req.countries).values
    if req.exclude_countries:
        mask &= ~f["cur_country"].isin(req.exclude_countries).values
    if req.early_career_friendly:
        mask &= (f["n_mentees_recent"].values >= 2)
    if excl:
        mask &= ~f["author_id"].isin(excl).values
    # stage 1: approximate neighbours from FAISS plus graph neighbours; then exact re-scoring
    _, nn = ix["hnsw"].search(qvec[None, :], 2000)
    cand = set(nn[0][nn[0] >= 0].tolist()) | set(np.where(net > 0)[0].tolist())
    cand = np.array(sorted(c for c in cand if mask[c]), dtype=int)
    if len(cand) == 0:
        return [], w
    X = np.column_stack([np.asarray(feats[n])[cand] for n in FEATURES])
    wv = np.array([w[n] for n in FEATURES], np.float32)
    s = X @ wv
    order = np.argsort(-s)[: (k or req.k)]
    top = cand[order]
    rows = f.iloc[top].copy()
    rows["score"] = s[order]
    contrib = X[order] * wv
    ev = evidence(rows["author_id"].tolist(), qvec)
    out = []
    for i, (_, r) in enumerate(rows.iterrows()):
        out.append({
            "author_id": r["author_id"], "name": r["author_name"], "institution": r["cur_inst_name"],
            "inst_id": r["cur_inst_id"], "country": r["cur_country"], "score": float(r["score"]),
            "features": {n: float(X[order][i, j]) for j, n in enumerate(FEATURES)},
            "contributions": {n: float(contrib[i, j]) for j, n in enumerate(FEATURES)},
            "n_recent": int(num(r["n_recent"])), "h_index": int(num(r["h_index"])), "citations": int(num(r["citations"])),
            "n_mentees_recent": int(num(r["n_mentees_recent"])), "fwci": num(r["fwci_recent"], None), "early_career_share": num(r["early_career_share"]),
            "last_year": int(r["last_year"]), "first_year": int(r["first_year"]),
            "topics": json.loads(r["top_topics"]), "works_by_year": json.loads(r["works_by_year"]),
            "flagged": bool(r["flagged"]) if pd.notna(r["flagged"]) else False,
            "evidence": ev.get(r["author_id"], []),
        })
    return out, w


@app.post("/api/match")
def match(req: MatchRequest):
    res, w = run_match(req)
    return {"results": res, "weights": w, "n": len(res)}


@app.post("/api/labs")
def labs(req: MatchRequest):
    res, w = run_match(req, k=300)
    if not res:
        return {"labs": []}
    df = pd.DataFrame([{**r, "inst_id": r["inst_id"]} for r in res if r["inst_id"]])
    labs_ = []
    for (iid, inst, cc), g in df.sort_values("score", ascending=False).groupby(["inst_id", "institution", "country"]):
        labs_.append({"inst_id": iid, "institution": inst, "country": cc,
                      "score": float(g["score"].head(3).sum()), "matching": len(g),
                      "people": g.head(5)[["author_id", "name", "score"]].to_dict("records"),
                      "recent_works": int(g["n_recent"].sum()), "mentees": int(g["n_mentees_recent"].sum())})
    labs_.sort(key=lambda x: -x["score"])
    return {"labs": labs_[:20]}


# ---------------------------------------------------------------------------- researcher / institution
@app.get("/api/researcher/{aid}")
def researcher(aid: str):
    r = q("SELECT * FROM researchers WHERE author_id = ?", [aid])
    if r.empty:
        raise HTTPException(404, "Researcher not found")
    p = records(r)[0]
    p["top_topics"] = json.loads(p["top_topics"])
    p["works_by_year"] = json.loads(p["works_by_year"])
    p["all_years"] = records(q("""SELECT year, count(*) works FROM work_authors WHERE author_id = ? GROUP BY 1 ORDER BY 1""", [aid]))
    p["topics"] = records(q("""SELECT topic_name, subfield_name, n_works, n_recent FROM researcher_topics
                               WHERE author_id = ? ORDER BY n_works DESC LIMIT 12""", [aid]))
    p["timeline"] = records(q("SELECT year, country, n FROM author_country_year WHERE author_id = ? ORDER BY year", [aid]))
    p["institutions"] = records(q("""SELECT year, inst_id, inst_name, country, n FROM author_institution_year
                                     WHERE author_id = ? ORDER BY year, n DESC""", [aid]))
    p["papers"] = records(q("""SELECT w.work_id, w.title, w.year, w.doi, w.cited_by_count, w.topic_name, wa.position
                               FROM work_authors wa JOIN works w USING (work_id) WHERE wa.author_id = ?
                               ORDER BY w.year DESC, w.cited_by_count DESC LIMIT 40""", [aid]))
    p["coauthors"] = records(q("""SELECT e.co author_id, r.author_name name, r.cur_inst_name institution, r.cur_country country,
                                  e.weight, e.last_year FROM (
                                    SELECT CASE WHEN a = ? THEN b ELSE a END co, weight, last_year FROM coauthor_edges WHERE a = ? OR b = ?) e
                                  LEFT JOIN researchers r ON r.author_id = e.co ORDER BY e.weight DESC LIMIT 20""", [aid, aid, aid]))
    p["moves"] = records(q("""SELECT from_country, to_country, move_year, from_inst_name, to_inst_name, to_active
                              FROM moves WHERE author_id = ? ORDER BY move_year""", [aid]))
    ix = index()
    if aid in ix["pos"].index:
        v = ix["V"][ix["pos"][aid]]
        sims = ix["V"] @ v
        top = np.argsort(-sims)[1:9]
        sim = ix["feats"].iloc[top][["author_id", "author_name", "cur_inst_name", "cur_country"]].copy()
        sim["sim"] = sims[top]
        p["similar"] = records(sim)
    else:
        p["similar"] = []
    return p


@app.get("/api/researcher/{aid}/network")
def network(aid: str, limit: int = 40):
    e1 = q("""SELECT a, b, weight FROM coauthor_edges WHERE a = ? OR b = ? ORDER BY weight DESC LIMIT ?""", [aid, aid, limit])
    nodes = set(e1["a"]) | set(e1["b"]) | {aid}
    e2 = q("""SELECT a, b, weight FROM coauthor_edges WHERE a IN (SELECT unnest(?)) AND b IN (SELECT unnest(?))""",
           [list(nodes), list(nodes)])
    info = q("""SELECT author_id id, author_name name, cur_country country, cur_inst_name institution, n_recent, h_index
                FROM researchers WHERE author_id IN (SELECT unnest(?))""", [list(nodes)])
    return {"nodes": records(info), "links": records(e2.rename(columns={"a": "source", "b": "target"})), "center": aid}


@app.get("/api/institution/{iid}")
def institution(iid: str):
    tr = q("""SELECT year, any_value(inst_name) inst_name, any_value(country) country, any_value(inst_type) inst_type,
                     sum(researchers) researchers, sum(author_works) author_works
              FROM institution_year WHERE inst_id = ? GROUP BY year ORDER BY year""", [iid])
    if tr.empty:
        raise HTTPException(404, "Institution not found")
    top = q("""SELECT author_id, author_name, n_recent, h_index, n_mentees_recent, early_career_share, top_topics
               FROM researchers WHERE cur_inst_id = ? ORDER BY n_recent DESC LIMIT 25""", [iid])
    top["top_topics"] = top["top_topics"].map(json.loads)
    topics = q("""SELECT topic_name, subfield_name, n_works FROM institution_topics WHERE inst_id = ?
                  ORDER BY n_works DESC LIMIT 15""", [iid])
    inflow = q("""SELECT from_country country, count(DISTINCT author_id) n FROM moves WHERE to_inst_id = ? AND to_active >= 2
                  GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", [iid])
    outflow = q("""SELECT to_country country, count(DISTINCT author_id) n FROM moves WHERE from_inst_id = ? AND to_active >= 2
                   GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", [iid])
    last = tr.iloc[-1]
    return {"inst_id": iid, "name": last["inst_name"], "country": last["country"], "type": last["inst_type"],
            "trajectory": records(tr[["year", "researchers", "author_works"]]), "people": records(top),
            "topics": records(topics), "inflow": records(inflow), "outflow": records(outflow)}


# ---------------------------------------------------------------------------- mobility
def _mf(persist, quality):
    return f"min_persist = {int(persist)} AND quality_filter = {'true' if quality else 'false'}"


@app.get("/api/mobility/summary")
def mobility_summary(persist: int = 2, quality: bool = True, country: str = "PK", since: int = 2000):
    c = country.upper()
    f = _mf(persist, quality)
    yearly = q(f"""SELECT move_year AS "year",
                      sum(CASE WHEN from_country = ? THEN researchers ELSE 0 END) outflow,
                      sum(CASE WHEN to_country = ? THEN researchers ELSE 0 END) inflow
                   FROM mob_country_flows WHERE {f} AND (from_country = ? OR to_country = ?) AND move_year >= ?
                   GROUP BY 1 ORDER BY 1""", [c, c, c, c, since])
    dest = q(f"""SELECT to_country country, sum(researchers) n FROM mob_country_flows
                 WHERE {f} AND from_country = ? AND move_year >= ? GROUP BY 1 ORDER BY 2 DESC""", [c, since])
    src = q(f"""SELECT from_country country, sum(researchers) n FROM mob_country_flows
                WHERE {f} AND to_country = ? AND move_year >= ? GROUP BY 1 ORDER BY 2 DESC""", [c, since])
    out = {"country": c, "yearly": records(yearly), "destinations": records(dest), "sources": records(src),
           "total_out": int(dest["n"].sum()) if len(dest) else 0, "total_in": int(src["n"].sum()) if len(src) else 0}
    if c == config.HOME_COUNTRY:
        st = q(f"""SELECT status, sum(researchers) n FROM mob_pk_status {'WHERE NOT flagged' if quality else ''}
                   GROUP BY 1 ORDER BY 2 DESC""")
        out["status"] = records(st)
        out["dest_institutions"] = records(q(f"""SELECT to_inst_id inst_id, to_inst_name name, to_country country,
                sum(researchers) n FROM mob_pk_institution_flows WHERE {f} AND from_country = ? AND to_country != ?
                AND to_inst_name IS NOT NULL GROUP BY 1,2,3 ORDER BY 4 DESC LIMIT 20""", [c, c]))
        out["origin_institutions"] = records(q(f"""SELECT from_inst_id inst_id, from_inst_name name, sum(researchers) n
                FROM mob_pk_institution_flows WHERE {f} AND from_country = ? AND to_country != ? AND from_inst_name IS NOT NULL
                GROUP BY 1,2 ORDER BY 3 DESC LIMIT 15""", [c, c]))
        sk = q(f"""SELECT from_inst_name src, to_country dst, sum(researchers) n FROM mob_pk_institution_flows
                   WHERE {f} AND from_country = ? AND to_country != ? AND from_inst_name IS NOT NULL GROUP BY 1,2""", [c, c])
        if len(sk):
            top_src = sk.groupby("src")["n"].sum().nlargest(8).index
            top_dst = sk.groupby("dst")["n"].sum().nlargest(8).index
            sk = sk[sk["src"].isin(top_src)]
            sk["dst"] = np.where(sk["dst"].isin(top_dst), sk["dst"], "Other")
            sk = sk.groupby(["src", "dst"], as_index=False)["n"].sum()
        out["sankey"] = records(sk)
        out["career_stage"] = records(q(f"""SELECT career_age, sum(researchers) n FROM mob_pk_career_stage
                WHERE {f} AND from_country = ? AND to_country != ? AND career_age BETWEEN 0 AND 30 GROUP BY 1 ORDER BY 1""", [c, c]))
        out["subfields"] = records(q(f"""SELECT main_subfield subfield, sum(researchers) n FROM mob_pk_subfields
                WHERE {f} AND from_country = ? AND to_country != ? AND main_subfield IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", [c, c]))
    return out


@app.get("/api/mobility/movers")
def movers(limit: int = 100, to_country: Optional[str] = None):
    sql = """SELECT author_id, author_name, from_inst_name, to_inst_name, to_country, move_year, career_age,
                    h_index, cur_inst_name, cur_country, main_subfield
             FROM mob_pk_movers WHERE NOT flagged"""
    params = []
    if to_country:
        sql += " AND to_country = ?"
        params.append(to_country.upper())
    return records(q(sql + " ORDER BY move_year DESC, h_index DESC NULLS LAST LIMIT ?", params + [limit]))


@app.get("/api/mobility/sensitivity")
def sensitivity(country: str = "PK"):
    c = country.upper()
    return records(q("""SELECT min_persist, quality_filter, sum(researchers) moves_out FROM mob_country_flows
                        WHERE from_country = ? GROUP BY 1, 2 ORDER BY 1, 2""", [c]))


@app.get("/api/mobility/world")
def world(persist: int = 2, quality: bool = True, since: int = 2015, limit: int = 40):
    f = _mf(persist, quality)
    return records(q(f"""SELECT from_country, to_country, sum(researchers) n FROM mob_country_flows
                         WHERE {f} AND move_year >= ? GROUP BY 1, 2 ORDER BY 3 DESC LIMIT ?""", [since, limit]))


# ---------------------------------------------------------------------------- topics, eval, pipeline
@app.get("/api/topics/trends")
def topic_trends(scope: str = "global", limit: int = 25):
    col = "pk_works" if scope == "pk" else "works"
    df = q(f"""WITH t AS (SELECT topic_name, subfield_name, year, sum({col}) n FROM topic_trends GROUP BY 1,2,3),
               agg AS (SELECT topic_name, any_value(subfield_name) subfield,
                         sum(CASE WHEN year BETWEEN 2023 AND 2025 THEN n ELSE 0 END) recent,
                         sum(CASE WHEN year BETWEEN 2020 AND 2022 THEN n ELSE 0 END) prior,
                         max(CASE WHEN year BETWEEN 2023 AND 2025 THEN n ELSE 0 END) peak,
                         max(CASE WHEN year BETWEEN 2015 AND 2022 THEN n ELSE 0 END) peak_before
                       FROM t GROUP BY 1)
               -- steady growth only: no single year holds >60% of the recent window, and no
               -- one-year spike beyond 8x the earlier peak (OpenAlex topic re-labelling artifacts)
               SELECT topic_name, subfield, recent, prior, (recent + 1.0) / (prior + 1.0) growth FROM agg
               WHERE recent >= 10 AND prior >= 5 AND peak <= 0.6 * recent AND peak <= 8 * greatest(peak_before, 1)
               ORDER BY growth DESC LIMIT ?""",
           [limit])
    series = q(f"""SELECT topic_name, year, sum({col}) n FROM topic_trends WHERE topic_name IN (SELECT unnest(?))
                   AND year BETWEEN 2015 AND 2025 GROUP BY 1, 2 ORDER BY 2""", [df["topic_name"].head(6).tolist()])
    return {"rising": records(df), "series": records(series)}


@app.get("/api/eval")
def eval_results():
    p = S / "eval" / "results.json"
    if not p.exists():
        raise HTTPException(404, "Run the evaluation first")
    return json.loads(p.read_text())


@app.get("/api/eval/encoders")
def eval_encoders():
    p = S / "eval" / "encoder_comparison.json"
    if not p.exists():
        raise HTTPException(404, "No encoder comparison")
    return json.loads(p.read_text())


@app.get("/api/pipeline")
def pipeline():
    out = json.loads((S / "stats.json").read_text())
    b = S / "bench" / "scaling.json"
    out["scaling"] = json.loads(b.read_text()) if b.exists() else None
    return out


@app.get("/api/analysis")
def analysis():
    p = S / "analysis.json"
    if not p.exists():
        raise HTTPException(404, "Run python -m supervisormatch.serving.analysis first")
    return json.loads(p.read_text())


@app.get("/api/presets")
def presets():
    return PRESETS
