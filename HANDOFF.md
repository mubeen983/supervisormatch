# SupervisorMatch: project handoff (read this first in a new chat)

## ▶ PRESENTATION DAY: how to run the demo
1. Open Terminal and run:
   ```bash
   cd /Users/mc/Desktop/BigDataProject && ./scripts/serve.sh
   ```
2. Wait ~30 s until you see `Ready` (Next.js) and `Uvicorn running` (API). Open **http://localhost:3000**.
3. Do one warm-up search on /match before presenting. Searches take ~1 s and pages are instant (everything is precomputed).
4. **Do NOT re-run the pipeline**; it takes hours. Only the app needs to run. No internet needed.
5. Ctrl+C in that terminal stops everything.
6. **Keep the charger plugged in.** On the night of the build the battery ran flat and the Mac hibernated.
7. If a background job is still running when you present (e.g. the SPECTER evaluation), stop it so the demo is fast:
   `pkill -f supervisormatch.ml` (safe: results already in the app stay; the Methodology page keeps the last finished evaluation).

Suggested demo path: Home (data scale) → Find supervisors ("Low-resource NLP for Urdu", exclude PK) → open a researcher (network, career path, email draft) → Labs tab → Mobility observatory (map, flows, Sankey, sensitivity) → Topic trends → Methodology (lineage funnel, benchmark table, encoder comparison, scaling chart).

## Final results (full build, 216 snapshot files)
- Snapshot: 464.8M works / 1,898 files / 744 GB pinned (2026-10-14). Streamed 216 files in a seeded random order (15.3% of all works, 71.1M works scanned), CS works kept.
- Silver: 2,361,907 works · 6,050,234 authorship rows · 25,506,972 citation edges · 2,455,180 authors
- Gold: 1.37M / 1.71M researchers at the 2020 / 2023 cutoffs; 102,831 rankable supervisors in the FAISS index; 720,823 MiniLM-embedded abstracts
- Mobility: 50,310 international moves (persistence ≥2); 959 out of Pakistan
- Evaluation (test cutoff 2023, 1,541 students, 79,202 candidates, quality-filtered): GBM R@10 6.5%, MRR 0.030; linear tuned 5.8% / 0.029; dense MiniLM 3.1% / 0.012; TF-IDF 1.9% / 0.008; citation count ~0.1% / 0.001. Pakistan-linked subset (n=99): GBM 7.1% vs 0% for both baselines.
- Encoder comparison (full scale, `data/serving/eval/encoder_comparison.json`, 242,270 SPECTER-embedded works): retrieval pool SPECTER 31.7% vs MiniLM 31.4%; R@10 after boosted re-ranking MiniLM 6.5% vs SPECTER 5.5%; dense-only MiniLM 3.1% vs SPECTER 1.6%. MiniLM serves the index.
- Scaling benchmark: `data/serving/bench/scaling.json` (see the Methodology page).


Last updated: 2026-12-20, ~01:15. Written for a new Claude session (or teammate) picking up the work.

## 1. What the project is

Final-year Big Data Analytics project (Fall 2026), team: Mubeen Tariq (B04-0923-000025), Abdullah Imran (B04-0923-000055).
The proposal/report defines 5 objectives; the build follows it closely:

- **RO1 Pipeline**: Spark bronze/silver/gold lakehouse over the OpenAlex snapshot + scaling benchmark (10/25/50/100%).
- **RO2 Ranker**: `score = w1·cos + w2·A (activity) + w3·C (regional collab) + w4·E (early-career share)` + extras; also a gradient-boosted re-ranker.
- **RO3 Evaluation**: historical move prediction (student's pre-move papers → retrieve their future new senior co-author), Recall@10 / MRR vs TF-IDF and citation-count baselines, with/without author-quality filter.
- **RO4 Mobility**: moves of Pakistan-affiliated researchers from modal affiliation country per year, with quality filters + sensitivity.
- **RO5 Serving**: FastAPI backend + Next.js frontend.

The user wants a serious, end-user-quality product ("not basic, real big data"). Keep that bar.

## 2. Environment facts (important)

- Machine: Apple M1, **8 GB RAM**, 8 cores, ~70 GB free disk. Network to S3 only **~3 MB/s**, so the full 744 GB snapshot can't be processed locally. We stream a **pinned, seeded random sample of snapshot files**.
- Python venv: `.venv/` (Python 3.14). Java 17 is project-local in `.jdk/` and is picked up automatically by `src/supervisormatch/spark.py`.
- Node 24 at `~/.local/node/bin`. Frontend in `web/` (Next 16, React 19, Tailwind 4, Recharts, d3).
- Run Python with `PYTHONPATH=src .venv/bin/python ...`.
- If HTTPS fails in Python, set `SSL_CERT_FILE=$(.venv/bin/python -c "import certifi;print(certifi.where())")`.
- **FAISS + PyTorch OpenMP clash** segfaults; `serving/api.py` sets `KMP_DUPLICATE_LIB_OK=TRUE` and imports torch before faiss. Keep that order anywhere both are used.
- Spark tuned for 8 GB: `local[4]`, 5g driver, 32 MB input splits, silver intermediate persisted DISK_ONLY (see `config.py`, `spark.py`). `local[*]` with 4g went out of memory.
- LightGBM can't load (no libomp), so sklearn HistGradientBoosting is used instead.
- OpenAlex API key (user pasted it in chat earlier): set as `OPENALEX_API_KEY` env only if re-downloading the API sample. It is not stored in any file. Suggest the user regenerate it.

## 3. Data that exists

| Path | What |
|---|---|
| `data/raw/works/*.gz` | API sample (~36k CS works): Pakistan-affiliated works, a random global sample, full histories of the 800 most active PK authors. Second bronze source. |
| `data/lake/_meta/snapshot_manifest.json`, `snapshot_pin.json` | Pinned OpenAlex snapshot 2026-10-14: 464,765,485 works, 1,898 Parquet files, 744 GB. |
| `data/lake/_meta/bronze_progress.jsonl` | One line per streamed file (rows scanned/kept, bytes, seconds). Resumable. |
| `data/lake/bronze/works_snapshot/seq=NNNNN.parquet` | CS works extracted from each snapshot file (seq = position in seeded random order). |
| `data/lake/silver/*` | Delta: works, authorships, citations, author_quality |
| `data/lake/gold/as_of=2027/*`, `as_of=2020`, `as_of=2023` | Delta gold features (2027 = all data for serving; 2020/2023 = evaluation cutoffs) |
| `data/lake/gold/mobility/*` | Delta: author_country_year, runs, moves |
| `data/lake/gold/eval/cohort_T=2020`, `cohort_T=2023` | Evaluation cohorts |
| `data/lake/gold/embeddings/minilm/`, `specter/` | float16 shards + id files (incremental) |
| `data/serving/` | Parquet serving snapshot, FAISS index (`index/minilm`), `stats.json`, `mobility/*.parquet`, `eval/results.json`, `bench/scaling.json` (after benchmark) |
| `data/lake/_meta/runs.jsonl` | Pipeline run log |

Rehearsal-scale numbers (54 files): 594k silver works, 1.52M authorship rows, 5.5M citation edges, 841k researchers, 22k rankable supervisors, cohorts of 409 (2020) and 544 (2023) students, 185k MiniLM-embedded works, 43.7k SPECTER-embedded works.

## 4. Code map

```
src/supervisormatch/
  config.py                 all settings + env overrides (SM_LAKE, SM_SERVING, SM_RAW, SM_SPARK_MASTER, ...)
  spark.py                  Spark + Delta session
  lake/bronze_extract.py    streaming S3 extractor (pyarrow, nested-column pruning, CS filter, seeded size-weighted order, 3 workers, --hours cap)
  lake/silver.py            Spark: union snapshot+API, dedup, abstract rebuild (SQL higher-order fns), scope flags, authorships, citations, author_quality
  lake/gold.py              Spark, as_of param: researcher_features (A, C, E, h, topic shift, current affiliation, is_candidate), topics, coauthor_edges, work_authors; analytics tables when as_of = all data
  lake/mobility.py          Spark: modal country runs → moves; serving aggregates for persistence 1/2/3 × quality filter; PK institution flows, career stage, subfields, status, movers
  ml/embed.py               MiniLM (all in-scope) / SPECTER (--subset eval), incremental
  ml/profiles.py            recency-weighted researcher vectors (sparse matmul), FAISS HNSW index build
  ml/ranker.py              CandidatePool: 8 features (fit, A, C, E, impact, recency, cites, network), hybrid retrieval, linear or model scoring
  ml/cohort.py              Spark cohort extraction (students, new senior co-author targets, pre-move refs)
  ml/evaluate.py            benchmark: baselines, weight tuning on 2020, GBM, bootstrap CIs, PK subset, quality filter on/off → data/serving/eval/results.json
  serving/export.py         gold → data/serving Parquet + FAISS + stats.json
  serving/api.py            FastAPI: /api/match, /labs, /researcher/{id}, /researcher/{id}/network, /institution/{id}, /search, /mobility/summary|movers|sensitivity|world, /topics/trends, /eval, /pipeline, /presets, /stats, /meta/countries
  bench/scaling.py          scaling benchmark → data/serving/bench/scaling.json
  pipeline.py               DAG runner: silver, gold, gold_asof, mobility, cohorts, embed, export, evaluate (+ bronze)
flows/quarterly_refresh.py  Prefect flow (prefect installed, loads OK)
notebooks/analytics_duckdb.ipynb       executed; DuckDB + Delta time travel
notebooks/full_snapshot_databricks.py  full 1,898-file run on a cluster
web/                        Next.js app: pages / (home), /match, /researcher/[id], /institution/[id], /mobility, /topics, /shortlist, /methodology
scripts/download_sample.py  API sample downloader (needs OPENALEX_API_KEY)
scripts/make_synthetic.py   synthetic data for tests
scripts/serve.sh            starts API :8000 + web :3000
tests/conftest.py, tests/test_lakehouse.py   9 end-to-end tests on a temp mini lakehouse (all pass)
README.md                   full documentation
```

## 5. Status

### Done and verified
- Bronze streaming from S3 (running now; about 207+ files by ~01:15, auto-stops at the 4.5 h cap).
- Silver, gold (3 cutoffs), mobility, cohorts: rehearsed on 54 files after the memory fix.
- MiniLM + SPECTER embeddings (incremental), FAISS index, export.
- Evaluation works with both models. Rehearsal result (n=127 test students, pool 1000): GBM MiniLM MRR 0.040 / R@10 6.3%; TF-IDF MRR 0.018; citation-count MRR 0.0097; retrieval pool upper bound 49% (MiniLM), 57% (SPECTER). Small n, so wide CIs; report honestly.
- API: every endpoint tested. Web: all pages built (`next build` passes) and checked in the browser.
- 9/9 tests pass, README, Prefect flow, both notebooks.
- Old v1 code (Streamlit app, ingest/graph/rank modules) was deleted; v1 is superseded.

### Left to do (in order)
1. **Wait for bronze to finish** (`outputs/bronze_extract.log`; the process `supervisormatch.lake.bronze_extract` exits by itself).
2. **Final full run on all streamed files:**
   ```bash
   PYTHONPATH=src SM_SHUFFLE=32 .venv/bin/python -W ignore -m supervisormatch.pipeline --models minilm,specter
   ```
   (silver → gold → gold_asof → mobility → cohorts → embed (only new works) → export → evaluate). Expect ~1–1.5 h. Watch for OOM. If it happens, lower to `SM_SPARK_MASTER=local[3]` or raise `SM_SHUFFLE`.
3. **Scaling benchmark:** `PYTHONPATH=src .venv/bin/python -m supervisormatch.bench.scaling` (~1 h; 6 Spark runs).
4. **Restart the API** so it loads the new snapshot: kill the `uvicorn supervisormatch.serving.api` process, then run `./scripts/serve.sh` (or uvicorn + `npx next start -p 3000` in `web/`). Rebuild web (`npx next build`) if pages changed.
5. Re-run tests: `PYTHONPATH=src .venv/bin/pytest -q`.
6. Re-execute the notebook: `cd notebooks && ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace analytics_duckdb.ipynb`.
7. Check each web page in the browser with the final data (home stats, match, researcher, institution, mobility, topics, methodology eval + scaling sections).
8. Give the user final numbers: data volumes per layer, eval table, mobility headline findings, scaling results.

### Nice-to-have ideas not done
- Results write-up for the final report (Results/Discussion chapter) from `results.json`, `scaling.json` and the mobility parquet files.
- Process more snapshot files (the extractor resumes: increase `--files`, rerun `bronze_extract`).
- ORCID-conflict quality rule (needs `authorships.author.observed_orcids` added to the bronze COLUMNS; would require re-streaming).
- Git repo (folder is not a git repo; nothing committed).
- Optional: dark mode, deploy.

## 6. Known caveats to keep stating
- The sample is not a census: numbers describe the streamed sample plus the API histories of PK authors.
- OpenAlex author disambiguation noise; mobility numbers are always shown with and without the quality filter.
- Fit is not an opening; the mentorship proxy uses the last-author convention.
- Topic trends: OpenAlex re-labelling artifacts are filtered (prior ≥ 5 papers).

## 7. Running services right now
- Bronze extractor (background, self-terminates).
- API on 127.0.0.1:8000 (uvicorn) and web on :3000 (`next start`), started by Claude; serving the 54-file rehearsal snapshot until step 4.
- The old Streamlit command in Terminal tab 0 (port 8501) points at deleted v1 code and can be stopped.

## Final paper
`paper/SupervisorMatch_Final_Paper.pdf` and `.docx` (26 pages), built by `paper/build_paper.py` from figures made by `paper/make_figures.py`.

## Analysis dashboard
New page `/analysis` (nav: Analysis). Data from `data/serving/analysis.json`, built by `python -m supervisormatch.serving.analysis` (also runs automatically after the evaluate stage). Sections: key findings, data, researchers, network, ranking evaluation, mobility, topics, scaling.

## Deployment (public)
- **Website:** https://supervisormatch-hazel.vercel.app (Vercel Hobby, project `supervisormatch`). Precomputed pages
  (home stats, Analysis, Mobility incl. all PK filter combos and 25+ countries, Topics, Methodology, ~100 profiles)
  are baked in as `web/public/snapshot/*.json` and work 24/7 even when the laptop is off.
- **Live search** (matcher, all profiles, labs) runs 24/7 on the Vercel project `supervisormatch-api`
  (`deploy/vercel-api/`, deployed by `./scripts/deploy_api.sh`); the website's `SM_API_URL` points at it. The laptop is
  no longer needed. Its data is built by `scripts/build_cloud_api.py` (bundle in `deploy/vercel-api/data/`, remote
  tables in the HF dataset's `cloud_api/`). Hugging Face Docker Spaces need PRO, which is why Vercel is used.
- `./scripts/go_live.sh` (Cloudflare tunnel from this Mac) is kept only as a fallback.
- Redeploy the website only: `./scripts/deploy_web.sh` (stages a git-free copy in `~/.cache/supervisormatch-vercel`,
  because Vercel Hobby blocks CLI deploys whose commit author isn't the account owner).
- Refresh the snapshot after data changes: API on :8000, then `.venv/bin/python scripts/make_snapshot.py`, then deploy.
- Code: private GitHub repo `supervisormatch`.
