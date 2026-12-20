"""Build the data for the always-on cloud API (deploy/vercel-api), so live search works without this laptop.

Two parts:
  deploy/vercel-api/data/   bundled inside the Vercel Python function (fast, in-memory):
      encoder/              MiniLM query encoder exported to ONNX + tokenizer (no PyTorch needed)
      cand.parquet          the 102,831 rankable supervisors (all researcher features)
      cand_vecs.npy         their profile vectors, float16, in index order
      ev_*.npy/parquet      vectors + metadata of their in-scope 2018+ papers (match evidence)
      search.parquet        name search table, small tables (moves, institution_*)
  ~/.cache/supervisormatch-remote/   uploaded to a Hugging Face dataset and read on demand with DuckDB
      range requests: per-researcher tables sorted by key with small row groups, so a lookup
      reads one or two row groups instead of the whole file.

  PYTHONPATH=src .venv/bin/python scripts/build_cloud_api.py
"""
import json
import shutil
import sys
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "data" / "serving"
OUT = ROOT / "deploy" / "vercel-api" / "data"
REMOTE = Path.home() / ".cache" / "supervisormatch-remote"


def export_encoder():
    import torch
    from sentence_transformers import SentenceTransformer

    d = OUT / "encoder"
    d.mkdir(parents=True, exist_ok=True)
    st = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    bert = st[0].auto_model.eval()
    st[0].tokenizer.save_pretrained(str(d))
    for f in d.iterdir():
        if f.name != "tokenizer.json":
            f.unlink()

    class Wrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, input_ids, attention_mask, token_type_ids):
            return self.m(input_ids=input_ids, attention_mask=attention_mask, token_type_ids=token_type_ids).last_hidden_state

    ex = st.tokenizer(["hello world", "a longer example sentence"], padding=True, return_tensors="pt")
    torch.onnx.export(Wrap(bert), (ex["input_ids"], ex["attention_mask"], ex["token_type_ids"]), str(d / "model.onnx"),
                      input_names=["input_ids", "attention_mask", "token_type_ids"], output_names=["hidden"],
                      dynamic_axes={k: {0: "b", 1: "t"} for k in ["input_ids", "attention_mask", "token_type_ids"]} | {"hidden": {0: "b", 1: "t"}},
                      opset_version=17, dynamo=False)
    # check against sentence-transformers
    sys.path.insert(0, str(ROOT / "deploy" / "vercel-api"))
    from api.encoder import Encoder
    texts = ["Low-resource NLP for Urdu", "graph neural networks for drug discovery " * 30]
    a = Encoder(d).encode(texts)
    b = st.encode(texts, normalize_embeddings=True)
    print("encoder cosine vs sentence-transformers:", (a * b).sum(1))


def main():
    enc = OUT / "encoder"
    keep = "--skip-encoder" in sys.argv and enc.exists()
    if keep:
        shutil.move(enc, OUT.parent / "_encoder")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    if keep:
        shutil.move(OUT.parent / "_encoder", enc)
    REMOTE.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET threads=4; SET memory_limit='4GB'")
    for t in ["researchers", "works", "work_authors", "researcher_topics", "coauthor_edges", "author_institution_year",
              "author_country_year", "moves", "institution_year", "institution_topics", "topic_trends"]:
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{S / f'{t}.parquet'}')")
    idx = S / "index" / "minilm"
    con.execute(f"CREATE TABLE ids AS SELECT author_id, row_number() OVER () - 1 AS i FROM read_parquet('{idx / 'ids.parquet'}')")

    # --- candidates (index order) and their vectors
    con.execute(f"""COPY (SELECT r.* FROM ids JOIN researchers r USING (author_id) ORDER BY ids.i)
                    TO '{OUT / 'cand.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    V = np.load(idx / "vectors.npy").astype(np.float32)
    np.save(OUT / "cand_vecs.npy", V.astype(np.float16))
    (OUT / "meta.json").write_text((idx / "meta.json").read_text())

    # --- evidence: candidates' in-scope papers since 2018, int8 vectors, CSR by candidate index
    sys.path.insert(0, str(ROOT / "src"))
    from supervisormatch.ml.embed import load_store
    wids, wvecs = load_store("minilm")
    import pyarrow as pa
    con.register("wpos", pa.table({"work_id": pa.array(np.asarray(wids).astype(str)), "row": pa.array(np.arange(len(wids)))}))
    ev = con.execute("""SELECT ids.i, w.work_id, wpos.row, w.title, w.year, w.doi, w.cited_by_count
                        FROM work_authors wa JOIN ids USING (author_id) JOIN works w USING (work_id) JOIN wpos USING (work_id)
                        WHERE w.in_scope AND w.year >= 2018 ORDER BY ids.i, w.year DESC""").fetchnumpy()
    uw, inv = np.unique(ev["row"], return_inverse=True)
    ev = np.clip(np.round(wvecs[uw].astype(np.float32) * 127), -127, 127).astype(np.int8)
    np.save(OUT / "ev_vecs_0.npy", ev[: len(ev) // 2])  # two halves: Vercel uploads files of at most 100 MB
    np.save(OUT / "ev_vecs_1.npy", ev[len(ev) // 2:])
    np.save(OUT / "ev_link.npy", np.stack([ev["i"].astype(np.int32), inv.astype(np.int32)], 1))
    con.register("evw", pa.table({"k": np.arange(len(uw)), "row": uw}))
    con.execute(f"""COPY (SELECT evw.k, w.work_id, w.title, w.year, w.doi, w.cited_by_count FROM evw
                          JOIN wpos USING (row) JOIN works w USING (work_id) ORDER BY evw.k)
                    TO '{OUT / 'ev_works.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    print(f"evidence: {len(ev['i']):,} links, {len(uw):,} works")

    # --- small tables bundled whole
    con.execute(f"""COPY (SELECT author_id id, author_name name, cur_inst_name inst, cur_country country, n_recent, is_candidate,
                                 lower(author_name) lname FROM researchers)
                    TO '{OUT / 'search.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    shutil.copytree(S / "mobility", OUT / "mobility")
    for t in ["moves", "institution_year", "institution_topics", "topic_trends"]:
        con.execute(f"COPY {t} TO '{OUT / f'{t}.parquet'}' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"""COPY (SELECT cur_inst_id, author_id, author_name, n_recent, h_index, n_mentees_recent, early_career_share, top_topics
                          FROM researchers WHERE cur_inst_id IS NOT NULL QUALIFY row_number() OVER (PARTITION BY cur_inst_id ORDER BY n_recent DESC) <= 25)
                    TO '{OUT / 'inst_people.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""COPY (SELECT cur_country code, count(*) candidates FROM researchers WHERE is_candidate AND cur_country IS NOT NULL
                          GROUP BY 1 ORDER BY 2 DESC) TO '{OUT / 'countries.parquet'}' (FORMAT parquet)""")
    for f in ["stats.json", "analysis.json"]:
        shutil.copy(S / f, OUT / f)
    for sub in ["eval", "bench"]:
        if (S / sub).exists():
            shutil.copytree(S / sub, OUT / sub)
    st = json.loads((S / "stats.json").read_text())
    st["countries"] = con.execute("SELECT count(DISTINCT cur_country) FROM researchers").fetchone()[0]
    st["institutions"] = con.execute("SELECT count(DISTINCT inst_id) FROM institution_year").fetchone()[0]
    st["works"] = con.execute("SELECT count(*) FROM works").fetchone()[0]
    st["in_scope_works"] = con.execute("SELECT count(*) FROM works WHERE in_scope").fetchone()[0]
    (OUT / "stats.json").write_text(json.dumps(st))

    # --- remote, sorted by lookup key, small row groups
    def rcopy(name, sql, rg=8192):
        con.execute(f"COPY ({sql}) TO '{REMOTE / f'{name}.parquet'}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {rg})")
        print(f"  remote {name}: {(REMOTE / f'{name}.parquet').stat().st_size / 1e6:,.0f} MB", flush=True)

    rcopy("researchers", "SELECT * FROM researchers ORDER BY author_id", 4096)
    rcopy("author_papers", """SELECT wa.author_id, w.work_id, w.title, w.year, w.doi, w.cited_by_count, w.topic_name, wa.position,
                                     w.in_scope FROM work_authors wa JOIN works w USING (work_id) ORDER BY wa.author_id, w.year DESC""", 4096)
    rcopy("researcher_topics", "SELECT * FROM researcher_topics ORDER BY author_id")
    rcopy("author_country_year", "SELECT * FROM author_country_year ORDER BY author_id")
    rcopy("author_institution_year", "SELECT * FROM author_institution_year ORDER BY author_id")
    rcopy("edges", """SELECT a, b, weight, last_year FROM (SELECT a, b, weight, last_year FROM coauthor_edges
                      UNION ALL SELECT b, a, weight, last_year FROM coauthor_edges) ORDER BY a, weight DESC""")
    if "--skip-encoder" not in sys.argv:
        export_encoder()
    total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"bundle {total / 1e6:,.0f} MB in {OUT}; remote tables in {REMOTE}")


if __name__ == "__main__":
    main()
