"""SupervisorMatch cloud API: the same endpoints as src/supervisormatch/serving/api.py, sized for a
serverless function (Vercel Python, 2 GB RAM) so live search works 24/7 without the project laptop.

What changes versus the laptop API (results are the same model and data):
  * query encoder: all-MiniLM-L6-v2 exported to ONNX (identical vectors, no PyTorch)
  * retrieval: exact cosine over all 102,831 supervisor vectors (float16) instead of approximate FAISS HNSW
  * match evidence: candidates' in-scope 2018+ papers with their full 384-d vectors (int8)
  * per-researcher tables (papers, topics, co-authors, affiliations) are read on demand with DuckDB
    HTTP range requests from the public Hugging Face dataset (sorted by author id, small row groups)
  * "use my OpenAlex profile": the applicant's own papers come live from the OpenAlex API

Data: built by scripts/build_cloud_api.py into ./data (bundled) and the dataset's cloud_api/ folder (remote).
"""
import functools
import json
import math
import os
import re
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import duckdb
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api.encoder import Encoder

D = Path(__file__).resolve().parent / "data"
REMOTE = os.environ.get("SM_REMOTE", "https://huggingface.co/datasets/mubeen3434/supervisormatch-data/resolve/main/cloud_api").rstrip("/")
HOME_COUNTRY = "PK"
REGIONS = {"PK": "collab_pk_people", "South Asia": "collab_south_asia_people"}
FEATURES = ["fit", "A", "C", "E", "impact", "recency", "cites", "network"]
PRESETS = {
    "balanced": {"fit": 1.0, "A": 0.10, "C": 0.05, "E": 0.10, "impact": 0.05, "recency": 0.02, "cites": 0.20, "network": 0.10},
    "topic": {"fit": 1.0, "A": 0.0, "C": 0.0, "E": 0.0, "impact": 0.0, "recency": 0.0, "cites": 0.0, "network": 0.0},
    "mentorship": {"fit": 1.0, "A": 0.10, "C": 0.05, "E": 0.35, "impact": 0.0, "recency": 0.05, "cites": 0.1, "network": 0.05},
    "pakistan": {"fit": 1.0, "A": 0.10, "C": 0.30, "E": 0.15, "impact": 0.0, "recency": 0.02, "cites": 0.1, "network": 0.1},
    "established": {"fit": 1.0, "A": 0.15, "C": 0.0, "E": 0.05, "impact": 0.30, "recency": 0.02, "cites": 0.1, "network": 0.05},
}

app = FastAPI(title="SupervisorMatch cloud API", version="2.0-cloud")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------------------- data access
def rt(name):  # remote table
    p = f"{REMOTE}/{name}.parquet"
    return f"read_parquet('{p}')"


def lt(name):  # bundled table
    return f"read_parquet('{D / f'{name}.parquet'}')"


@functools.lru_cache(1)
def db():
    con = duckdb.connect(config={"threads": "4"})
    if REMOTE.startswith("http"):
        ext = "/tmp/duckdb_ext"
        os.makedirs(ext, exist_ok=True)
        con.execute(f"SET extension_directory='{ext}'")
        con.execute("INSTALL httpfs; LOAD httpfs")
        con.execute("SET enable_http_metadata_cache=true")
    for t in ["moves", "institution_year", "institution_topics", "topic_trends", "inst_people", "search", "countries"]:
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM {lt(t)}")
    for t in ["country_flows", "pk_institution_flows", "pk_career_stage", "pk_subfields", "pk_status", "pk_movers"]:
        con.execute(f"CREATE VIEW mob_{t} AS SELECT * FROM read_parquet('{D / 'mobility' / f'{t}.parquet'}')")
    for t in ["researchers", "author_papers", "researcher_topics", "author_country_year", "author_institution_year", "edges"]:
        con.execute(f"CREATE VIEW r_{t} AS SELECT * FROM {rt(t)}")
    return con


def clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (np.floating,)):
        return clean(float(v))
    if isinstance(v, (np.integer,)):
        return int(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def q(sql, params=None):
    cur = db().cursor()
    cur.execute(sql, params or [])
    cols = [c[0] for c in cur.description]
    return [{c: clean(v) for c, v in zip(cols, row)} for row in cur.fetchall()]


def par(**jobs):
    """Run independent queries in parallel (each remote lookup is a few HTTP range requests)."""
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        return {k: f.result() for k, f in futs.items()}


def pct_rank(x):
    x = np.nan_to_num(np.asarray(x, np.float64))
    order = x.argsort(kind="mergesort")
    xs = x[order]
    # average rank of ties, as pandas rank(pct=True, method="average")
    _, first, counts = np.unique(xs, return_index=True, return_counts=True)
    avg = first + (counts + 1) / 2.0
    r = np.empty(len(x))
    r[order] = np.repeat(avg, counts)
    return (r / len(x)).astype(np.float32)


@functools.lru_cache(1)
def encoder():
    return Encoder(D / "encoder")


@functools.lru_cache(1)
def index():
    con = duckdb.connect()
    cur = con.execute(f"SELECT * FROM {lt('cand')}")
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    f = {c: np.array([r[i] for r in rows], dtype=object) for i, c in enumerate(cols)}
    num = lambda c: np.array([np.nan if v is None else float(v) for v in f[c]])  # noqa: E731
    as_of = json.loads((D / "meta.json").read_text())["as_of"]
    ids = f["author_id"].astype(str)
    V = np.load(D / "cand_vecs.npy").astype(np.float32)
    static = {
        "A": pct_rank(num("n_recent")),
        "E": (np.nan_to_num(num("early_career_share")) * np.minimum(1, num("n_last_author_recent") / 5)).astype(np.float32),
        "impact": pct_rank(num("h_index")),
        "recency": np.clip(1 - (as_of - 1 - num("last_year")) / 3, 0, 1).astype(np.float32),
    }
    regions = {r: pct_rank(num(c)) for r, c in REGIONS.items()}
    link = np.load(D / "ev_link.npy")
    order = np.argsort(link[:, 0], kind="stable")
    link = link[order]
    starts = np.searchsorted(link[:, 0], np.arange(len(ids) + 1))
    ev_cur = con.execute(f"SELECT work_id, title, year, doi, cited_by_count FROM {lt('ev_works')} ORDER BY k")
    ev_works = ev_cur.fetchall()
    return {"ids": ids, "V": V, "f": f, "num": num, "static": static, "regions": regions,
            "pos": {a: i for i, a in enumerate(ids)}, "cols": cols,
            "ev_link": link[:, 1], "ev_start": starts, "ev_vecs": np.concatenate([np.load(D / "ev_vecs_0.npy"), np.load(D / "ev_vecs_1.npy")]),
            "ev_works": ev_works}


@app.on_event("startup")
def warm():
    try:
        index()
        encoder().encode(["warm up"])
    except Exception as e:  # pragma: no cover
        print("warm-up failed:", e)


# ---------------------------------------------------------------------------- basics
@app.get("/api/health")
def health():
    return {"ok": True, "mode": "cloud"}


@app.get("/api/stats")
def stats():
    return json.loads((D / "stats.json").read_text())


@app.get("/api/search")
def search(q_: str = Query(..., alias="q", min_length=2), limit: int = 8):
    like = f"%{q_.lower()}%"
    people = q("""SELECT id, name, inst, country, n_recent FROM search WHERE lname LIKE ?
                  ORDER BY is_candidate DESC, n_recent DESC LIMIT ?""", [like, limit])
    inst = q("""SELECT inst_id id, any_value(inst_name) name, any_value(country) country, sum(researchers) researchers
                FROM institution_year WHERE lower(inst_name) LIKE ? AND year >= 2020
                GROUP BY inst_id ORDER BY researchers DESC LIMIT ?""", [like, limit])
    return {"researchers": people, "institutions": inst}


@app.get("/api/meta/countries")
def countries():
    return q("SELECT * FROM countries")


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


def resolve_author(ident: str) -> Optional[str]:
    m = re.search(r"(A\d{6,})", ident.strip(), re.I)
    return m.group(1).upper() if m else None


def openalex_works(aid):
    """The applicant's recent papers (title + abstract) from the public OpenAlex API."""
    url = (f"https://api.openalex.org/works?filter=author.id:{aid}&sort=publication_year:desc&per_page=30"
           "&select=id,title,abstract_inverted_index,publication_year")
    req = urllib.request.Request(url, headers={"User-Agent": "SupervisorMatch/2.0 (student project)"})
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
        res = json.loads(r.read())["results"]
    out = []
    for w in res:
        inv = w.get("abstract_inverted_index") or {}
        words = sorted((p, t) for t, ps in inv.items() for p in ps)
        out.append((w.get("publication_year") or 0, f"{w.get('title') or ''}. {' '.join(t for _, t in words)}"))
    return [o for o in out if len(o[1]) > 20]


def applicant(req: MatchRequest):
    vecs, me = [], set()
    if req.text.strip():
        vecs.append(encoder().encode([req.text])[0])
    if req.author:
        aid = resolve_author(req.author)
        if not aid:
            raise HTTPException(400, "Enter an OpenAlex author id such as A5023888391")
        me = {aid}
        try:
            works = openalex_works(aid)
        except Exception:
            works = []
        if not works:
            raise HTTPException(404, f"No papers found for {aid} on OpenAlex")
        years = np.array([y for y, _ in works], float)
        wv = encoder().encode([t for _, t in works])
        w = np.power(0.5, (years.max() - years) / 2.0)
        v = (wv * w[:, None]).sum(0)
        vecs.append(v / np.linalg.norm(v))
    if not vecs:
        raise HTTPException(400, "Describe your interests or give your OpenAlex author id")
    v = np.mean(vecs, axis=0)
    return (v / np.linalg.norm(v)).astype(np.float32), me


def network_scores(ix, me):
    out = np.zeros(len(ix["ids"]), np.float32)
    if not me:
        return out, set()
    aid = next(iter(me))
    co = [r["b"] for r in q("SELECT b FROM r_edges WHERE a = ?", [aid])]
    excl = set(co) | me
    if co:
        hop = q("SELECT b cand, count(*) n FROM r_edges WHERE a IN (SELECT unnest(?)) GROUP BY 1", [co])
        for r in hop:
            p = ix["pos"].get(r["cand"])
            if p is not None:
                out[p] = min(1.0, r["n"] / max(len(co), 1))
    return out, excl


def evidence(ix, positions, qvec, per=3):
    out = {}
    for p in positions:
        ks = ix["ev_link"][ix["ev_start"][p]:ix["ev_start"][p + 1]]
        if not len(ks):
            out[ix["ids"][p]] = []
            continue
        sims = ix["ev_vecs"][ks].astype(np.float32) @ qvec / 127.0
        best = np.argsort(-sims)[:per]
        out[ix["ids"][p]] = [dict(zip(["work_id", "title", "year", "doi", "cited_by_count"], map(clean, ix["ev_works"][ks[b]])),
                                  sim=float(sims[b]))
                             for b in best]
    return out


def run_match(req: MatchRequest, k=None):
    ix = index()
    qvec, me = applicant(req)
    w = dict(PRESETS.get(req.preset, PRESETS["balanced"]))
    if req.weights:
        w.update({k_: float(v) for k_, v in req.weights.items() if k_ in FEATURES})
    f, num = ix["f"], ix["num"]
    net, excl = network_scores(ix, me)
    n = len(ix["ids"])
    feats = {"fit": ix["V"] @ qvec, **ix["static"], "C": ix["regions"].get(req.region, ix["regions"]["PK"]),
             "cites": np.zeros(n, np.float32), "network": net}
    mask = np.nan_to_num(num("n_recent")) >= req.min_recent
    cc = f["cur_country"]
    if req.countries:
        mask &= np.isin(cc, req.countries)
    if req.exclude_countries:
        mask &= ~np.isin(cc, req.exclude_countries)
    if req.early_career_friendly:
        mask &= np.nan_to_num(num("n_mentees_recent")) >= 2
    if excl:
        mask &= ~np.isin(ix["ids"], list(excl))
    # stage 1: exact nearest neighbours (2,000) plus graph neighbours; stage 2: feature re-scoring
    fit = np.where(mask, feats["fit"], -np.inf)
    nn = np.argpartition(-fit, min(2000, n - 1))[:2000]
    cand = np.array(sorted(set(nn.tolist()) | set(np.where(net > 0)[0].tolist())), int)
    cand = cand[mask[cand]]
    if len(cand) == 0:
        return [], w
    X = np.column_stack([np.asarray(feats[c])[cand] for c in FEATURES])
    wv = np.array([w[c] for c in FEATURES], np.float32)
    s = X @ wv
    order = np.argsort(-s)[: (k or req.k)]
    top = cand[order]
    contrib = X[order] * wv
    ev = evidence(ix, top, qvec)
    g = lambda c, p: clean(f[c][p])  # noqa: E731
    out = []
    for i, p in enumerate(top):
        out.append({
            "author_id": ix["ids"][p], "name": g("author_name", p), "institution": g("cur_inst_name", p),
            "inst_id": g("cur_inst_id", p), "country": g("cur_country", p), "score": float(s[order][i]),
            "features": {c: float(X[order][i, j]) for j, c in enumerate(FEATURES)},
            "contributions": {c: float(contrib[i, j]) for j, c in enumerate(FEATURES)},
            "n_recent": int(g("n_recent", p) or 0), "h_index": int(g("h_index", p) or 0), "citations": int(g("citations", p) or 0),
            "n_mentees_recent": int(g("n_mentees_recent", p) or 0), "fwci": g("fwci_recent", p),
            "early_career_share": g("early_career_share", p) or 0.0,
            "last_year": int(g("last_year", p)), "first_year": int(g("first_year", p)),
            "topics": json.loads(g("top_topics", p) or "[]"), "works_by_year": json.loads(g("works_by_year", p) or "{}"),
            "flagged": bool(g("flagged", p)) if g("flagged", p) is not None else False,
            "evidence": ev.get(ix["ids"][p], []),
        })
    return out, w


@app.post("/api/match")
def match(req: MatchRequest):
    res, w = run_match(req)
    return {"results": res, "weights": w, "n": len(res)}


@app.post("/api/labs")
def labs(req: MatchRequest):
    res, _ = run_match(req, k=300)
    groups = {}
    for r in sorted(res, key=lambda r: -r["score"]):
        if r["inst_id"]:
            groups.setdefault((r["inst_id"], r["institution"], r["country"]), []).append(r)
    labs_ = [{"inst_id": iid, "institution": inst, "country": cc,
              "score": float(sum(x["score"] for x in g[:3])), "matching": len(g),
              "people": [{"author_id": x["author_id"], "name": x["name"], "score": x["score"]} for x in g[:5]],
              "recent_works": int(sum(x["n_recent"] for x in g)), "mentees": int(sum(x["n_mentees_recent"] for x in g))}
             for (iid, inst, cc), g in groups.items()]
    labs_.sort(key=lambda x: -x["score"])
    return {"labs": labs_[:20]}


# ---------------------------------------------------------------------------- researcher / institution
@app.get("/api/researcher/{aid}")
def researcher(aid: str):
    r = par(
        main=lambda: q("SELECT * FROM r_researchers WHERE author_id = ?", [aid]),
        papers=lambda: q("""SELECT work_id, title, year, doi, cited_by_count, topic_name, position FROM r_author_papers
                            WHERE author_id = ? ORDER BY year DESC, cited_by_count DESC""", [aid]),
        topics=lambda: q("""SELECT topic_name, subfield_name, n_works, n_recent FROM r_researcher_topics
                            WHERE author_id = ? ORDER BY n_works DESC LIMIT 12""", [aid]),
        timeline=lambda: q("SELECT year, country, n FROM r_author_country_year WHERE author_id = ? ORDER BY year", [aid]),
        insts=lambda: q("""SELECT year, inst_id, inst_name, country, n FROM r_author_institution_year
                           WHERE author_id = ? ORDER BY year, n DESC""", [aid]),
        co=lambda: q("SELECT b, weight, last_year FROM r_edges WHERE a = ? ORDER BY weight DESC LIMIT 20", [aid]),
        moves=lambda: q("""SELECT from_country, to_country, move_year, from_inst_name, to_inst_name, to_active
                           FROM moves WHERE author_id = ? ORDER BY move_year""", [aid]),
    )
    if not r["main"]:
        raise HTTPException(404, "Researcher not found")
    p = r["main"][0]
    p["top_topics"] = json.loads(p["top_topics"] or "[]")
    p["works_by_year"] = json.loads(p["works_by_year"] or "{}")
    years = {}
    for w in r["papers"]:
        years[w["year"]] = years.get(w["year"], 0) + 1
    p["all_years"] = [{"year": y, "works": n} for y, n in sorted(years.items())]
    p["topics"], p["timeline"], p["institutions"], p["moves"] = r["topics"], r["timeline"], r["insts"], r["moves"]
    p["papers"] = r["papers"][:40]
    names = {x["author_id"]: x for x in q("""SELECT author_id, author_name, cur_inst_name, cur_country FROM r_researchers
                                              WHERE author_id IN (SELECT unnest(?))""", [[c["b"] for c in r["co"]]])} if r["co"] else {}
    p["coauthors"] = [{"author_id": c["b"], "name": names.get(c["b"], {}).get("author_name"),
                       "institution": names.get(c["b"], {}).get("cur_inst_name"), "country": names.get(c["b"], {}).get("cur_country"),
                       "weight": c["weight"], "last_year": c["last_year"]} for c in r["co"]]
    ix = index()
    if aid in ix["pos"]:
        sims = ix["V"] @ ix["V"][ix["pos"][aid]]
        top = np.argsort(-sims)[1:9]
        p["similar"] = [{"author_id": ix["ids"][t], "author_name": clean(ix["f"]["author_name"][t]),
                         "cur_inst_name": clean(ix["f"]["cur_inst_name"][t]), "cur_country": clean(ix["f"]["cur_country"][t]),
                         "sim": float(sims[t])} for t in top]
    else:
        p["similar"] = []
    return p


@app.get("/api/researcher/{aid}/network")
def network(aid: str, limit: int = 40):
    e1 = q("SELECT a, b, weight FROM r_edges WHERE a = ? ORDER BY weight DESC LIMIT ?", [aid, limit])
    nodes = sorted({aid} | {e["b"] for e in e1})
    r = par(
        e2=lambda: q("""SELECT a source, b target, weight FROM r_edges WHERE a IN (SELECT unnest(?)) AND b IN (SELECT unnest(?))
                        AND a < b""", [nodes, nodes]),
        info=lambda: q("""SELECT author_id id, author_name name, cur_country country, cur_inst_name institution, n_recent, h_index
                          FROM r_researchers WHERE author_id IN (SELECT unnest(?))""", [nodes]),
    )
    return {"nodes": r["info"], "links": r["e2"], "center": aid}


@app.get("/api/institution/{iid}")
def institution(iid: str):
    tr = q("""SELECT year, any_value(inst_name) inst_name, any_value(country) country, any_value(inst_type) inst_type,
                     sum(researchers) researchers, sum(author_works) author_works
              FROM institution_year WHERE inst_id = ? GROUP BY year ORDER BY year""", [iid])
    if not tr:
        raise HTTPException(404, "Institution not found")
    top = q("""SELECT author_id, author_name, n_recent, h_index, n_mentees_recent, early_career_share, top_topics
               FROM inst_people WHERE cur_inst_id = ? ORDER BY n_recent DESC LIMIT 25""", [iid])
    for t in top:
        t["top_topics"] = json.loads(t["top_topics"] or "[]")
    topics = q("""SELECT topic_name, subfield_name, n_works FROM institution_topics WHERE inst_id = ?
                  ORDER BY n_works DESC LIMIT 15""", [iid])
    inflow = q("""SELECT from_country country, count(DISTINCT author_id) n FROM moves WHERE to_inst_id = ? AND to_active >= 2
                  GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", [iid])
    outflow = q("""SELECT to_country country, count(DISTINCT author_id) n FROM moves WHERE from_inst_id = ? AND to_active >= 2
                   GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", [iid])
    last = tr[-1]
    return {"inst_id": iid, "name": last["inst_name"], "country": last["country"], "type": last["inst_type"],
            "trajectory": [{k: t[k] for k in ["year", "researchers", "author_works"]} for t in tr], "people": top,
            "topics": topics, "inflow": inflow, "outflow": outflow}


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
    out = {"country": c, "yearly": yearly, "destinations": dest, "sources": src,
           "total_out": int(sum(d["n"] for d in dest)), "total_in": int(sum(s["n"] for s in src))}
    if c == HOME_COUNTRY:
        out["status"] = q(f"""SELECT status, sum(researchers) n FROM mob_pk_status {'WHERE NOT flagged' if quality else ''}
                              GROUP BY 1 ORDER BY 2 DESC""")
        out["dest_institutions"] = q(f"""SELECT to_inst_id inst_id, to_inst_name name, to_country country,
                sum(researchers) n FROM mob_pk_institution_flows WHERE {f} AND from_country = ? AND to_country != ?
                AND to_inst_name IS NOT NULL GROUP BY 1,2,3 ORDER BY 4 DESC LIMIT 20""", [c, c])
        out["origin_institutions"] = q(f"""SELECT from_inst_id inst_id, from_inst_name name, sum(researchers) n
                FROM mob_pk_institution_flows WHERE {f} AND from_country = ? AND to_country != ? AND from_inst_name IS NOT NULL
                GROUP BY 1,2 ORDER BY 3 DESC LIMIT 15""", [c, c])
        out["sankey"] = q(f"""WITH sk AS (SELECT from_inst_name src, to_country dst, sum(researchers) n FROM mob_pk_institution_flows
                   WHERE {f} AND from_country = ? AND to_country != ? AND from_inst_name IS NOT NULL GROUP BY 1,2),
                 ts AS (SELECT src FROM sk GROUP BY 1 ORDER BY sum(n) DESC LIMIT 8),
                 td AS (SELECT dst FROM sk GROUP BY 1 ORDER BY sum(n) DESC LIMIT 8)
                 SELECT src, CASE WHEN dst IN (SELECT dst FROM td) THEN dst ELSE 'Other' END dst, sum(n) n
                 FROM sk WHERE src IN (SELECT src FROM ts) GROUP BY 1, 2""", [c, c])
        out["career_stage"] = q(f"""SELECT career_age, sum(researchers) n FROM mob_pk_career_stage
                WHERE {f} AND from_country = ? AND to_country != ? AND career_age BETWEEN 0 AND 30 GROUP BY 1 ORDER BY 1""", [c, c])
        out["subfields"] = q(f"""SELECT main_subfield subfield, sum(researchers) n FROM mob_pk_subfields
                WHERE {f} AND from_country = ? AND to_country != ? AND main_subfield IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", [c, c])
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
    return q(sql + " ORDER BY move_year DESC, h_index DESC NULLS LAST LIMIT ?", params + [limit])


@app.get("/api/mobility/sensitivity")
def sensitivity(country: str = "PK"):
    return q("""SELECT min_persist, quality_filter, sum(researchers) moves_out FROM mob_country_flows
                WHERE from_country = ? GROUP BY 1, 2 ORDER BY 1, 2""", [country.upper()])


@app.get("/api/mobility/world")
def world(persist: int = 2, quality: bool = True, since: int = 2015, limit: int = 40):
    f = _mf(persist, quality)
    return q(f"""SELECT from_country, to_country, sum(researchers) n FROM mob_country_flows
                 WHERE {f} AND move_year >= ? GROUP BY 1, 2 ORDER BY 3 DESC LIMIT ?""", [since, limit])


# ---------------------------------------------------------------------------- topics, eval, pipeline
@app.get("/api/topics/trends")
def topic_trends(scope: str = "global", limit: int = 25):
    col = "pk_works" if scope == "pk" else "works"
    rising = q(f"""WITH t AS (SELECT topic_name, subfield_name, year, sum({col}) n FROM topic_trends GROUP BY 1,2,3),
               agg AS (SELECT topic_name, any_value(subfield_name) subfield,
                         sum(CASE WHEN year BETWEEN 2023 AND 2025 THEN n ELSE 0 END) recent,
                         sum(CASE WHEN year BETWEEN 2020 AND 2022 THEN n ELSE 0 END) prior,
                         max(CASE WHEN year BETWEEN 2023 AND 2025 THEN n ELSE 0 END) peak,
                         max(CASE WHEN year BETWEEN 2015 AND 2022 THEN n ELSE 0 END) peak_before
                       FROM t GROUP BY 1)
               SELECT topic_name, subfield, recent, prior, (recent + 1.0) / (prior + 1.0) growth FROM agg
               WHERE recent >= 10 AND prior >= 5 AND peak <= 0.6 * recent AND peak <= 8 * greatest(peak_before, 1)
               ORDER BY growth DESC LIMIT ?""", [limit])
    series = q(f"""SELECT topic_name, year, sum({col}) n FROM topic_trends WHERE topic_name IN (SELECT unnest(?))
                   AND year BETWEEN 2015 AND 2025 GROUP BY 1, 2 ORDER BY 2""", [[r["topic_name"] for r in rising[:6]]])
    return {"rising": rising, "series": series}


def _json(p, msg):
    if not p.exists():
        raise HTTPException(404, msg)
    return json.loads(p.read_text())


@app.get("/api/eval")
def eval_results():
    return _json(D / "eval" / "results.json", "Run the evaluation first")


@app.get("/api/eval/encoders")
def eval_encoders():
    return _json(D / "eval" / "encoder_comparison.json", "No encoder comparison")


@app.get("/api/pipeline")
def pipeline():
    out = json.loads((D / "stats.json").read_text())
    b = D / "bench" / "scaling.json"
    out["scaling"] = json.loads(b.read_text()) if b.exists() else None
    return out


@app.get("/api/analysis")
def analysis():
    return _json(D / "analysis.json", "No analysis")


@app.get("/api/presets")
def presets():
    return PRESETS
