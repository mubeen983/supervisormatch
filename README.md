# SupervisorMatch

**A research-graph engine for supervisor discovery and academic mobility analysis.**
Fundamentals of Big Data Analytics, Fall 2026 · Mubeen Tariq (B04-0923-000025) · Abdullah Imran (B04-0923-000055)

SupervisorMatch helps prospective graduate students find supervisors whose *current* research matches their
interests, and measures how researchers affiliated with Pakistani institutions move internationally. It runs on
a Spark + Delta Lake lakehouse built directly on the OpenAlex scholarly graph.

> It ranks **research fit and recent activity**, not openings. Bibliographic data cannot show who has funding
> or is taking students.

> **Data:** not included in the submission zip (≈6 GB). Published openly (CC0) at
> **https://huggingface.co/datasets/mubeen3434/supervisormatch-data**. See [`DATA.md`](DATA.md) for contents,
> download and restore steps.
>
> **Live site:** https://supervisormatch-hazel.vercel.app — fully online 24/7, including live supervisor search,
> every researcher profile and institution page (cloud API on Vercel, see [Deployment](#deployment)).
> **Final paper:** `paper/SupervisorMatch_Final_Paper.pdf`.

---

## What is in the product

| Page | What a user can do |
|---|---|
| **Find supervisors** | Describe interests or paste a statement of purpose, optionally add your own OpenAlex profile. Get ranked supervisors with a colour-coded score breakdown, the papers that explain each match, topic chips and activity sparklines. Choose a ranking style (balanced, pure fit, mentorship-focused, Pakistan-friendly, established labs) or fine-tune all 8 weights. Filter by country, activity and mentees. Switch to a **Labs** view, compare up to 4 people side by side, shortlist, export CSV. |
| **Researcher profile** | Publishing activity, career path from affiliations, international moves, interactive co-authorship network, topics (all-time vs. last 5 years), recent papers, frequent co-authors, nearest neighbours in the embedding index, and an outreach-email draft built from their papers. |
| **Institution** | Lab trajectory (researchers and papers per year, growth vs. the previous 5 years), research strengths, researchers, talent inflow and outflow. |
| **Mobility observatory** | Pakistan brain drain/circulation: KPIs, world choropleth, flows over time with net line, Sankey from Pakistani universities to destination countries, career stage at the move, fields of movers, top destination institutions, universities losing the most researchers, recent movers, and a sensitivity panel (persistence rule × author-quality filter). Any other country can be explored. |
| **Topic trends** | Fastest-growing CS topics worldwide and in Pakistan; click a topic to find supervisors. |
| **Shortlist** | Saved supervisors with outreach status and notes, CSV export (stored in the browser). |
| **Methodology** | Architecture, data lineage with row counts per layer, the move-prediction benchmark with 95% confidence intervals, tuned weights, feature importance, the scaling benchmark and limitations. |

## Architecture (report section 3.6)

```
OpenAlex S3 snapshot (Parquet, 1,898 files, 744 GB, pinned 2026-10-14 release + manifest)
   │  bronze_extract.py: streams files straight from S3, reads only the ~45% of bytes needed
   │  (nested-leaf column pruning), keeps Computer Science works, seeded size-weighted random
   │  file order (any prefix = random sample), resumable, 3 parallel workers
   ▼
BRONZE  data/lake/bronze/works_snapshot/seq=*.parquet        (+ data/raw: API histories of PK authors)
   │  silver.py (Spark): abstract rebuilt from inverted index with SQL higher-order functions,
   │  dedup on persistent ids (snapshot wins over API), type/retraction filters, scope flags
   │  (2015+, English, abstract ≥200 chars), authorship flattening, citation edges,
   │  author-quality signals (implausible productivity, >3 countries in one year)
   ▼
SILVER  Delta: works · authorships · citations · author_quality
   │  gold.py (Spark, as_of cutoff, so evaluation never sees the future):
   │  A activity · C regional collaboration (PK, South Asia) · E early-career share · h-index ·
   │  topic shift · current affiliation · co-authorship graph · topics · lab trajectories · topic trends
   │  mobility.py (Spark): modal country per author-year → runs → moves, persistence 1/2/3,
   │  with/without quality filter, origin/destination institutions, career stage, subfield
   │  cohort.py (Spark): historical move-prediction cohorts at T=2020 (validation) and T=2023 (test)
   ▼
GOLD    Delta: researcher_features · coauthor_edges · researcher_topics · work_authors · mobility/* · eval/*
   │  embed.py: MiniLM (all in-scope works, M1 GPU, incremental) · SPECTER (evaluation subset)
   │  profiles.py: recency-weighted researcher vectors (half-life 2y) via one sparse matmul → FAISS HNSW
   ▼
SERVING data/serving: Parquet + FAISS · DuckDB in-process · FastAPI (src/supervisormatch/serving/api.py)
   ▼
WEB     Next.js 16 + React 19 + Tailwind 4 + Recharts + d3 (web/)
```

Orchestration: `python -m supervisormatch.pipeline` runs the dependency-ordered DAG and logs each stage to
`data/lake/_meta/runs.jsonl`. `flows/quarterly_refresh.py` wraps it as a Prefect flow for quarterly snapshot
refreshes; Delta keeps every refresh as a new table version (time travel is shown in the analytics notebook).

### Ranking model (report section 3.8)

Two stages. **Retrieval:** FAISS nearest neighbours of the applicant vector, plus people they cite or who are
2 hops away in the co-author graph. **Re-ranking:**

`score(a|q) = w1·cos(v_a, v_q) + w2·A_a + w3·C_a + w4·E_a + w5·impact + w6·recency + w7·cites + w8·network`

Weights are tuned on the 2020 cutoff; a gradient-boosted re-ranker trained on the same cutoff is compared.

### Evaluation (RO3)

Students who started publishing within 6 years of the cutoff T and later published, at a new institution, a
first-author paper with a senior (last) author they had never worked with. Given only pre-T data, the system must
retrieve that senior co-author. Metrics: Recall@10, Recall@50, MRR, nDCG@10 with 95% bootstrap CIs; global cohort
and Pakistan-linked subset; with and without the author-quality filter. Baselines: global citation count,
same-subfield citation count, TF-IDF keyword match, dense-only. Results: `data/serving/eval/results.json` and the
Methodology page.

## Results of this build

**Data (pinned OpenAlex snapshot 2026-10-14; 216 of 1,898 files streamed in a seeded random order)**

| Layer | Rows |
|---|---|
| Works scanned from S3 | 71,099,277 |
| Bronze: computer science works | 2,759,842 |
| Silver: works (after dedup, filters, + API histories) | 2,361,907 |
| Silver: authorship rows | 6,050,234 |
| Silver: citation edges | 25,506,972 |
| Gold: researchers profiled | 2,455,180 |
| In-scope works embedded (MiniLM) | 720,823 |
| Rankable supervisors in the FAISS index | 102,831 |
| International moves (persistence ≥ 2 years) | 50,310 (959 out of Pakistan) |

**Move-prediction benchmark** (test cutoff 2023, 1,541 students, 79,202 candidates, quality-filtered)

| Method | Recall@10 | MRR |
|---|---|---|
| SupervisorMatch, gradient-boosted re-ranker | **6.5%** | **0.030** |
| SupervisorMatch, linear (tuned on 2020) | 5.8% | 0.029 |
| Dense MiniLM only | 3.1% | 0.012 |
| TF-IDF keyword match | 1.9% | 0.008 |
| Citation count (same subfield / global) | 0.1% | 0.002 / 0.001 |

Pakistan-linked students (n = 99): 7.1% Recall@10 for SupervisorMatch against 0% for both baselines.
Encoder comparison at full scale: MiniLM beats SPECTER (R@10 6.5% vs 5.5% after re-ranking; 3.1% vs 1.6% dense-only), with equal retrieval pools (31.4% vs 31.7%).
Network proximity and citation affinity are the most important re-ranking features.

**Scaling** (Apple M1, 8 GB, `local[4]`; silver + gold): 7.2M → 17.4M → 35.1M → 71.1M works scanned took
164 s → 291 s → 471 s → 923 s, so runtime grows sub-linearly in input size. At full size, 16 and 64 shuffle
partitions perform alike (922 s / 923 s); 200 partitions is slower (1,183 s) from task overhead on 4 cores.

## Running it

Requirements: Python 3.11+, Java 17 (a local JDK in `.jdk/` is picked up automatically), Node 20+.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
```bash
cd web && npm install && cd ..
```

**1. Bronze: stream the snapshot** (resumable; `--files` and `--hours` cap the sample)
```bash
PYTHONPATH=src .venv/bin/python -m supervisormatch.lake.bronze_extract --files 250 --workers 3 --hours 4.5
```
Optional second source, complete histories of Pakistan-linked researchers (needs a free OpenAlex API key):
```bash
OPENALEX_API_KEY=... .venv/bin/python scripts/download_sample.py --pk 6000 --global 8000 --authors 800
```

**2. Silver → gold → mobility → cohorts → embeddings → serving → evaluation**
```bash
PYTHONPATH=src .venv/bin/python -m supervisormatch.pipeline --models minilm,specter
```

**3. Scaling benchmark** (10/25/50/100% of bronze, then 16/64/200 shuffle partitions)
```bash
PYTHONPATH=src .venv/bin/python -m supervisormatch.bench.scaling
```

**4. Run the app** (API on :8000, web on :3000)
```bash
./scripts/serve.sh
```

**Tests** (build a full mini-lakehouse from synthetic data in a temp folder, then test every layer and the API)
```bash
PYTHONPATH=src .venv/bin/pytest -q
```

**Full snapshot on a cluster:** `notebooks/full_snapshot_databricks.py` runs the same silver/gold/mobility code over
all 1,898 files from S3 in `us-east-1`, with distributed embedding via `mapInPandas`.

**Ad hoc analytics:** `notebooks/analytics_duckdb.ipynb` (DuckDB over the serving layer, delta-rs time travel).

## Project layout

```
src/supervisormatch/
  config.py, spark.py            settings; Spark session with Delta Lake
  lake/bronze_extract.py         streaming S3 extractor (column pruning, sampling, resumable)
  lake/silver.py, gold.py        Spark ETL to Delta tables
  lake/mobility.py               migration runs, moves, sensitivity variants, serving aggregates
  ml/embed.py, profiles.py       embeddings, researcher vectors, FAISS index
  ml/ranker.py                   two-stage ranking with 8 features
  ml/cohort.py, evaluate.py      move-prediction benchmark
  serving/export.py, api.py      serving snapshot; FastAPI
  bench/scaling.py               scalability benchmark
  pipeline.py                    DAG runner with run log
flows/quarterly_refresh.py       Prefect flow
notebooks/                       Databricks full-snapshot notebook, DuckDB analytics notebook
web/                             Next.js frontend
scripts/                         API sample downloader, synthetic data generator, serve.sh
tests/                           end-to-end tests
```

## Limitations

- **Sample, not census.** On a laptop with ~3 MB/s to S3, the build streams a pinned random sample of snapshot files;
  the numbers describe that sample. The code is unchanged on the full snapshot.
- **Author disambiguation.** OpenAlex author profiles are algorithmic. Over-merged profiles are flagged, and every
  mobility figure is reported with and without the filter. `observed_orcids` was not extracted, so the ORCID-conflict
  rule from the proposal is replaced by productivity and multi-country rules.
- **Incomplete affiliations** make mobility counts lower bounds.
- **Proxies.** Last author = senior author and early first author = mentee are CS conventions.
- **Fit is not an opening.**


## Deployment

| Part | Where | How |
|---|---|---|
| Website | Vercel project `supervisormatch` → https://supervisormatch-hazel.vercel.app | `./scripts/deploy_web.sh` |
| Live API | Vercel project `supervisormatch-api` (Python function, `deploy/vercel-api/`) | `./scripts/deploy_api.sh` |
| Data | Hugging Face dataset `mubeen3434/supervisormatch-data` (CC0) | see `DATA.md` |

The cloud API serves the same endpoints as `src/supervisormatch/serving/api.py` over the **full serving data**: exact
cosine search over all 102,831 rankable supervisors (float16 vectors, no approximation), all 2.46M researchers in
name search and profiles, all 5.5M author–paper links and 13M directed co-authorship edges. To fit a serverless
function it uses the MiniLM encoder exported to ONNX (identical vectors to sentence-transformers, checked at build
time), and reads the per-researcher tables on demand from the dataset's `cloud_api/` folder with DuckDB HTTP range
requests (tables sorted by author id, small row groups). "Use my OpenAlex profile" reads the applicant's papers live
from the OpenAlex API. Rebuild its data after a pipeline run with
`PYTHONPATH=src .venv/bin/python scripts/build_cloud_api.py`, upload `~/.cache/supervisormatch-remote/` to the
dataset's `cloud_api/` folder, then run `./scripts/deploy_api.sh`.
