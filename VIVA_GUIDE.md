# SupervisorMatch: complete viva study guide

Everything we built, explained from zero: every step, every key term, every page of the app, the numbers to
remember, and likely viva questions with answers. Read it in order once, then use the sections to revise.

---

## Part 0. The 30-second pitch (memorise this)

> "SupervisorMatch is a big-data system built on OpenAlex, an open database of 465 million research papers.
> We streamed 71 million real papers from Amazon S3, processed them with Apache Spark into a Delta Lake
> lakehouse, and used AI embeddings to build a supervisor search engine for graduate applicants. It finds students'
> real future supervisors 3.3× better than keyword search. We also built the first open measurement of where
> Pakistan's computer science researchers move internationally. Everything is served through a FastAPI backend
> and a Next.js web app."

---

## Part 1. The problem and the idea

**Problem 1, choosing a supervisor.** Students applying for a Master's or PhD abroad must find a professor whose
research matches theirs. Today they use Google, outdated faculty pages and word of mouth. Pakistani students
rarely have contacts in foreign universities, so they are at a disadvantage. A bad match can waste years.

**Problem 2, brain drain.** People say Pakistan loses its researchers abroad, but there is no open, data-based study
showing how many leave, where they go, from which universities, and whether they come back. Similar studies exist
for India and Russia, but not Pakistan.

**Our idea.** Research papers record who wrote them, where the authors worked, what the paper is about, and who
they cite. Combine millions of papers and you can:
1. Know what every researcher is working on now, so you can match students to supervisors.
2. See the country each researcher worked in each year, so you can detect when they move abroad.

**Scope (from the report).** Computer science / AI papers. Papers from 2015 onward with English abstracts are used
for matching; papers from 2000 onward are used for career and mobility history.

---

## Part 2. Key terms glossary (viva vocabulary)

### Data terms
- **OpenAlex**: free, open database of the world's research: papers ("works"), authors, institutions, topics and
  citations. It replaced Microsoft Academic Graph (shut down in 2021).
- **Work**: OpenAlex's word for a paper (article, preprint or conference paper).
- **Snapshot**: a complete downloadable copy of OpenAlex at one point in time. We pinned the
  **2026-10-14 snapshot**: 464,765,485 works, 1,898 files, 744 GB.
- **Pinning**: recording exactly which snapshot version we used (saved in `snapshot_pin.json` with the manifest),
  so results are reproducible.
- **Manifest**: the list of all files in the snapshot with sizes and record counts.
- **Amazon S3**: Amazon's cloud file storage. OpenAlex hosts the snapshot there publicly, so no account is needed.
- **Parquet**: a **columnar** file format. Data is stored column by column, not row by row, so you can read only the
  columns you need. That makes it fast and compressed.
- **Column pruning**: reading only the needed columns from Parquet. We read ~45% of each file's bytes.
- **Predicate pushdown / filtering**: applying a condition (here "field = Computer Science") while reading, to discard
  unwanted rows early.
- **Nested data**: a field that contains lists or structures inside it. For example, `authorships` is a list of authors,
  each with a list of institutions.
- **Inverted index (abstract)**: OpenAlex doesn't store abstracts as plain text. It stores `{word: [positions]}`, e.g.
  `{"deep": [0], "learning": [1, 7]}`. We rebuilt the plain abstract by sorting the words by position.
- **Author disambiguation**: deciding which papers belong to the same real person. Hard: there are many "Muhammad
  Ali"s, and one person can appear under different spellings. OpenAlex does it automatically, and it makes mistakes.
- **Over-merged profile**: when two or more real people are wrongly combined into one OpenAlex author.
- **ORCID**: a unique researcher ID (like a passport number for scientists). Only some authors have one.
- **Affiliation**: the institution an author lists on a paper.

### Big-data and engineering terms
- **Big data, the 3 Vs**: Volume (744 GB, millions of rows), Variety (nested, text, graph, time series), Velocity
  (OpenAlex refreshes quarterly). Our project needs all three.
- **Apache Spark**: a distributed data-processing engine. It splits data into partitions and processes them in
  parallel across CPU cores (or across many machines in a cluster). We use **PySpark** (Spark from Python).
- **Partition**: a chunk of data processed by one task. More partitions means more parallelism but more overhead.
- **Shuffle**: when Spark must move data between partitions (for joins and group-bys). It's the most expensive
  operation; we measured it in MB in the scaling benchmark.
- **Lakehouse**: an architecture that keeps data in open files (Parquet) on cheap storage like a data lake, but adds
  database features (transactions, versions, schemas) like a data warehouse.
- **Bronze / silver / gold (medallion architecture)**:
  - **Bronze** = raw data as extracted (lightly filtered).
  - **Silver** = cleaned, deduplicated, joined, standardised.
  - **Gold** = business-ready features and aggregates used by applications.
- **Delta Lake**: a table format on top of Parquet that adds **ACID transactions** (safe writes), a **transaction log**,
  **schema enforcement** and **time travel** (read older versions of a table).
- **Time travel**: querying a table as it was at an earlier version. Demonstrated in the analytics notebook.
- **ETL**: Extract, Transform, Load, the general name for data pipelines.
- **DAG**: Directed Acyclic Graph, the order of pipeline steps where each depends on earlier ones
  (silver → gold → ...). Our `pipeline.py` is a DAG runner.
- **Orchestration**: automatically scheduling and running pipeline steps. We wrote a **Prefect** flow for quarterly
  refreshes.
- **DuckDB**: a fast in-process SQL database (like SQLite, but for analytics). The API uses it to query Parquet files.
- **delta-rs / deltalake**: a Python library to read Delta tables without Spark.
- **Persist / cache**: keeping an intermediate result so Spark doesn't recompute it. We persisted to disk to save RAM.
- **OOM (Out Of Memory)**: our first Spark run crashed with Java heap OOM on 8 GB RAM; we fixed it by tuning.

### Machine-learning and IR (information retrieval) terms
- **Embedding**: a list of numbers (a vector) that represents the *meaning* of text. Similar meanings give vectors
  that point in similar directions. Ours are 384 numbers (MiniLM) or 768 (SPECTER).
- **Sentence-BERT / Sentence Transformers**: neural models that turn sentences into embeddings.
- **MiniLM (all-MiniLM-L6-v2)**: a small, fast general-purpose sentence embedding model (384-d).
- **SPECTER**: a scientific-paper embedding model trained using citation links (papers that cite each other get
  similar vectors), 768-d. Heavier and slower.
- **Cosine similarity**: measures how similar two vectors are by the angle between them: 1 = same direction
  (very similar), 0 = unrelated.
- **Researcher profile vector**: the average of a researcher's paper embeddings, weighted so recent papers count more.
- **Recency weighting / half-life**: a paper's weight halves every 2 years (half-life = 2). A paper from 2025 counts
  fully; one from 2021 counts about a quarter.
- **FAISS**: Facebook AI Similarity Search, a library for very fast nearest-neighbour search over millions of vectors.
- **HNSW**: Hierarchical Navigable Small World, the graph-based approximate nearest-neighbour index we use in FAISS.
  It is very fast, finds almost exactly the same results as a full scan, and avoids comparing against every vector.
- **Nearest neighbour search**: finding the vectors closest to a query vector.
- **TF-IDF**: Term Frequency × Inverse Document Frequency, a classic keyword-matching method. Words that are frequent in
  a document but rare overall get high weight. It's our keyword baseline.
- **Baseline**: a simple method you compare against to prove your method adds value.
- **Two-stage retrieval**: Stage 1 quickly gets ~1,000 candidates; Stage 2 re-ranks them carefully with more features.
- **Re-ranking**: re-ordering candidates using a richer scoring function.
- **Feature**: a measurable input to the model (activity, mentorship, ...).
- **Percentile rank**: converting a value to "what fraction of people are below this" (0–1), so features are comparable.
- **Linear model**: score = weighted sum of features.
- **Gradient boosting (HistGradientBoosting)**: an ML model made of many small decision trees, each correcting the
  previous ones' errors. Used as our "learned re-ranker".
- **Permutation importance**: how much the model's accuracy drops when one feature is randomly shuffled. A bigger drop
  means a more important feature.
- **Hyperparameter / weight tuning**: we tried 400 random weight settings on the 2020 validation data and kept the best.
- **Data leakage**: accidentally using future information in training or testing. We prevent it with **as-of
  cutoffs** (strict chronological split).
- **Validation set vs test set**: validation (2020 cutoff) is used for tuning; test (2023 cutoff) is used only for the
  final score.
- **Cold start**: a new user with no history. Students with no papers can still type their interests.

### Evaluation metrics
- **Recall@10**: the share of students whose true supervisor appears in the top 10 results. Ours: **6.5%**.
- **Recall@50**: the same, for the top 50. Ours: **12.8%**.
- **MRR (Mean Reciprocal Rank)**: the average of 1/rank of the correct answer (rank 1 → 1.0, rank 10 → 0.1, not found → 0).
  It rewards putting the right person near the top. Ours: **0.030**.
- **nDCG@10**: normalised Discounted Cumulative Gain, a ranking-quality score that gives more credit to hits higher up.
- **Bootstrap confidence interval (95% CI)**: we resampled the students 1,000 times to estimate the uncertainty of
  each metric. The brackets on the Methodology page show it.
- **Pool upper bound**: the share of students whose true supervisor even made it into the 1,000-candidate pool. The
  re-ranker can't do better than this (**31%**).

### Mobility terms
- **Modal country**: the country that appears most often in an author's affiliations in a given year.
- **Run**: consecutive active years in the same country.
- **Move**: a change from one run's country to the next.
- **Persistence rule**: a move counts only if the new country lasts ≥ N active years (default 2), to filter out
  short visits and data errors.
- **Brain drain vs brain circulation**: drain = people leave and don't return; circulation = people leave and some
  come back.
- **Sankey diagram**: a flow chart where band width shows quantity (Pakistani universities → destination countries).
- **Choropleth map**: a map where countries are coloured by a value.
- **Sensitivity analysis**: re-running the analysis under different assumptions (persistence 1/2/3, quality filter
  on/off) to show how robust the results are.

### Web terms
- **API**: the interface the website uses to ask the backend for data.
- **FastAPI**: a Python web framework for building APIs.
- **Endpoint**: one API address, e.g. `/api/match`.
- **Next.js**: a React framework for building websites. **React**: a JavaScript UI library. **Tailwind CSS**: a styling
  system. **Recharts**: charts. **d3**: low-level visualisation (map, Sankey, network graph).
- **localhost:3000 / :8000**: the website runs on port 3000 and the API on port 8000 on your own machine.

---

## Part 3. Architecture overview

```
OpenAlex S3 snapshot (744 GB Parquet, 1,898 files)
        │  ① Bronze extractor (Python + pyarrow): stream, prune columns, keep CS
        ▼
BRONZE  216 Parquet files of CS works  (+ API sample of Pakistan-linked authors)
        │  ② Spark → Delta Lake
        ▼
SILVER  works · authorships · citations · author_quality
        │  ③ Spark → Delta Lake (features as of 2020, 2023, and today)
        ▼
GOLD    researcher features · co-author graph · topics · mobility moves · evaluation cohorts
        │  ④ AI embeddings (MiniLM, SPECTER) → researcher vectors → FAISS index
        ▼
SERVING Parquet + FAISS + DuckDB  →  ⑤ FastAPI backend  →  ⑥ Next.js website
```

Supporting pieces: ⑦ evaluation harness, ⑧ scaling benchmark, ⑨ pipeline DAG runner + Prefect flow,
⑩ notebooks (DuckDB analytics, Databricks full-snapshot version), ⑪ automated tests.

---

## Part 4. Every step in detail

### Step 0. Environment problems we solved
- Laptop: **Apple M1, 8 GB RAM, 8 cores**, internet to S3 about **3 MB/s**. At that speed, downloading all 744 GB would
  take ~60 hours, so we decided to process a **random sample** of files.
- Java was missing (Spark needs it), so we installed Java 17 locally inside the project.
- The OpenAlex API ran out of free anonymous quota, so we used a free API key for one supplementary download, and
  **switched the main data source to the S3 snapshot** (no key needed, and it's the real big-data route).

### Step 1. Supplementary API sample (`scripts/download_sample.py`)
Before the main pipeline, we pulled ~36,000 CS works through the OpenAlex API:
- 6,000 works with a Pakistani affiliation,
- 8,000 random global CS works,
- the **full publication histories of the 800 most active Pakistan-linked authors**.
**Why:** a random sample of snapshot files gives only fragments of each person's career. For mobility (did this
person move abroad?) you need complete career histories. This is the "second source" in bronze.

### Step 2. Bronze layer: streaming extraction (`lake/bronze_extract.py`)
What it does, file by file:
1. Downloads the snapshot **manifest** and pins the version.
2. Orders all 1,898 files in a **seeded, size-weighted random order** (seed 42). This means any prefix (the first 10%,
   25%, ...) is itself a random sample of OpenAlex, which is what the scaling benchmark relies on.
3. For each file, reads it **directly from S3 without saving it**, using pyarrow:
   - **Column pruning on nested leaves**: Parquet stores each nested sub-field separately, so we read only the needed
     ones (e.g. `authorships.author.id`, `institutions.country_code`) and skip big unneeded ones (concepts, keywords,
     locations, raw affiliation strings). That's **~45% of the bytes**.
   - Reads **row group by row group** (~48k rows at a time), so memory stays low.
   - **Filters** to `primary_topic.field = Computer Science` (CS is only ~2–5% of OpenAlex).
4. Writes the CS rows to `bronze/works_snapshot/seq=NNNNN.parquet`.
5. Logs each file (rows scanned, kept, bytes, seconds), so it can **resume** if interrupted.
6. Runs **3 files in parallel**.

Result: **216 files** in ~4.5 hours, **71,099,277 works scanned**, **2,759,842 CS works kept** (15.3% of all OpenAlex works; 216 of 1,898 files; only 49.2 GB of the 110 GB actually downloaded thanks to column pruning).

### Step 3. Silver layer: cleaning and integration (`lake/silver.py`, Spark → Delta)
1. **Union of the two sources** (snapshot + API), projected onto one common schema.
2. **Deduplication** by persistent work ID; the snapshot record wins over the API copy.
3. **Filters**: years 2000 to now, remove retracted papers, remove non-research types (editorials, errata, paratext...).
4. **Abstract reconstruction** from the inverted index, using Spark SQL *higher-order functions* (`transform`,
   `flatten`, `array_sort`), fully inside Spark, without slow Python code.
5. **Scope flags**: `has_abstract` (≥ 200 characters) and `in_scope` (2015+, English, has an abstract).
6. **Authorships table**: one row per (paper, author, institution), with author position (first/middle/last),
   corresponding-author flag, ORCID, institution and country.
7. **Citations table**: paper → referenced paper edges.
8. **Author-quality table**, which flags likely over-merged profiles:
   - more than 60 papers in one year ("implausible productivity"),
   - affiliated with more than 3 countries in the same year.

Output (Delta tables): **2,361,907 works, 6,050,234 authorship rows, 25,506,972 citation edges, 2,455,180 authors.**

### Step 4. Gold layer: features per researcher (`lake/gold.py`)
**Key idea, "as-of" cutoffs:** gold is computed three times: as of **2027** (all data, for the live app), and as of
**2020** and **2023** (only papers before that year, for fair evaluation without leakage).

Per researcher it computes:
- **A, activity**: papers in the last 5 years.
- **E, early-career share (mentorship)**: of the researcher's recent papers where they are **last author** (in CS the
  last author is usually the senior person or supervisor), what fraction have a **first author** within 3 years of
  their first paper (likely a student). Also **n_mentees**: how many distinct such early-career first authors.
- **C, regional collaboration**: number of distinct recent co-authors based in Pakistan (also South Asia).
- **h-index** within the dataset (h papers with ≥ h citations each).
- **Citations**, **FWCI** (field-weighted citation impact, from OpenAlex).
- **Topic shift**: how much their topics changed between the previous 5 years and the last 5 (1 − cosine similarity).
- **Current affiliation**: most frequent institution in their latest active year.
- **Top topics**, **papers per year**.
- **is_candidate**: rankable as a supervisor (≥ 2 recent papers and ≥ 1 last-author paper).

Plus:
- **Co-authorship graph**: an edge between every pair of authors who wrote together (with weight = number of papers).
  Papers with more than 30 authors are skipped (huge collaborations would explode the pair count).
- **Researcher topics**, **work_authors** (paper → authors), **institution trajectories** (researchers and papers
  per year), **institution topics**, **topic trends** (papers per topic per year, worldwide and Pakistan).

Results: **102,831 rankable supervisors** in the final index (117,862 before the quality filter and the requirement
of embedded papers).

### Step 5. Mobility analysis (`lake/mobility.py`)
1. For each author and year: the **modal country** (most papers).
2. Collapse consecutive years in the same country into **runs**.
3. A **move** = a change between runs. Recorded with origin and destination country and institution, move year,
   **career age** (years since first paper), gap years, and main subfield.
4. Variants: **persistence ≥ 1, 2 or 3 years** × **quality filter on/off** (the sensitivity analysis).
5. Pakistan status for every Pakistan-linked researcher: stayed, left, left and returned, joined from abroad.
6. Aggregates for the app: country-to-country flows per year (works for **any country**), Pakistani institution →
   destination flows (Sankey), career stage, subfields, list of movers.

Results: **50,310 international moves** (persistence ≥ 2); **959 out of Pakistan**; 18,967 Pakistan-linked researchers.

### Step 6. Evaluation cohorts (`ml/cohort.py`, Spark)
For a cutoff year T, a **student** is someone who:
- published their first paper in the 6 years before T (early career),
- has at least one first-author, in-scope paper before T (this is all the system may see).

Their **target** is a **senior (last) author** on one of the student's first-author papers in T…T+2, where:
- the student is at a **different institution** than before T (they moved),
- they had **never co-authored before T** (a genuinely new mentor).

Cohorts: **2,726 students for T = 2020** (validation) and **4,022 for T = 2023** (test). After requiring the target
to be a rankable candidate with a profile: **1,175 validation** and **1,541 test** students.

### Step 7. AI embeddings (`ml/embed.py`)
- Each in-scope paper's text = title + abstract (truncated to 256 tokens).
- **MiniLM** embedded **all 720,823 in-scope papers** on the M1's GPU (Apple "MPS") at ~125–180 papers/second.
- **SPECTER** embedded the **242,270 papers** the evaluation needs, at ~16–25 papers/second.
- **Incremental**: only new papers are embedded on a refresh.
- Stored as float16 shards (half precision to save space).

### Step 8. Researcher vectors and FAISS index (`ml/profiles.py`)
- **Profile vector** = recency-weighted average of a researcher's paper vectors from the last 5 years
  (weight = 0.5^((latest year − paper year)/2)), then normalised to length 1.
- Computed for everyone at once with one **sparse matrix multiplication** (authors × papers matrix ×
  paper-vector matrix), which scales to millions.
- **FAISS HNSW index** over the 102,831 candidate supervisors for millisecond search.

### Step 9. The ranking model (`ml/ranker.py`, used in the API)
**Stage 1, retrieval:** the ~2,000 nearest researchers by cosine similarity from FAISS, plus people in your
co-author network.

**Stage 2, re-ranking with 8 features (each scaled 0–1):**
| Feature | Meaning |
|---|---|
| fit | cosine similarity between your interests and their profile |
| A | recent activity (percentile) |
| C | regional ties: Pakistan or South Asia co-authors (percentile) |
| E | mentorship: early-career share × (senior papers / 5, capped) |
| impact | h-index (percentile) |
| recency | still publishing in the last 2 years |
| cites | how many of your references they wrote (if you give your profile) |
| network | co-authors of your co-authors (if you give your profile) |

**Score = w1·fit + w2·A + w3·C + w4·E + w5·impact + w6·recency + w7·cites + w8·network.** This is exactly the report's
formula (w1–w4) plus extras. The weights come from presets in the app, or were **tuned on the 2020 data** for the
evaluation. A **gradient-boosted model** trained on the 2020 cohort is the learned alternative.

### Step 10. Evaluation (`ml/evaluate.py`)
For each test student: compute their query vector from pre-2023 papers only, rank all candidates, and check where
their true future supervisor lands.

**Final results (test 2023, 1,541 students, 79,200 candidates, quality filter on):**
| Method | Recall@10 | Recall@50 | MRR |
|---|---|---|---|
| Retrieval pool (upper bound) | 31.4% | – | – |
| **SupervisorMatch boosted (MiniLM)** | **6.5%** | **12.8%** | **0.030** |
| SupervisorMatch linear tuned (MiniLM) | 5.8% | 11.3% | 0.029 |
| SupervisorMatch boosted (SPECTER) | 5.5% | 12.6% | 0.028 |
| SupervisorMatch linear default | 4.8% | 9.6% | 0.024 |
| Dense MiniLM only | 3.1% | 7.1% | 0.012 |
| Dense SPECTER only | 1.6% | 6.7% | 0.008 |
| TF-IDF keyword | 1.9% | 7.2% | 0.008 |
| Citation count (same subfield) | 0.1% | 2.1% | 0.002 |
| Citation count (global) | 0.1% | 1.2% | 0.001 |
| Random | ~0.013% | | |

- **Pakistan-linked subset (99 students):** SupervisorMatch 7.1% vs 0% for TF-IDF and citations.
- **Most important features (permutation importance):** network > cites > fit > impact > E > A > recency > C.
- **Tuned weights:** fit 1.0, network 0.39, cites 0.36, recency 0.32, A 0.23, impact 0.21, C 0.15, E 0.05.
- **Encoder comparison:** MiniLM beats SPECTER after re-ranking (6.5% vs 5.5%), with equal retrieval pools
  (31.4% vs 31.7%), and is much faster, so MiniLM powers the live app.

### Step 11. Scaling benchmark (`bench/scaling.py`)
Ran silver + gold on the first 10/25/50/100% of bronze files (each a random sample), then at 100% with 16 and 200
shuffle partitions:
| Sample | Works scanned | Total time | Shuffle |
|---|---|---|---|
| 10% | 7.2M | 164 s | 1.4 GB |
| 25% | 17.4M | 291 s | 3.6 GB |
| 50% | 35.1M | 471 s | 7.8 GB |
| 100% | 71.1M | 923 s | 15.8 GB |
| 100%, 16 partitions | | 922 s | |
| 100%, 200 partitions | | 1,183 s | |

**Interpretation:** 10× more data took ~5.6× more time, so runtime grows sub-linearly (fixed overheads get
amortised). Shuffle volume grows linearly with data. 200 partitions is slower on a 4-core laptop because of
per-task overhead; on a cluster with many cores more partitions would help.

### Step 12. Serving layer (`serving/export.py`, `serving/api.py`)
- Export copies gold tables to read-only Parquet files plus the FAISS index plus `stats.json`.
- **FastAPI** endpoints: `/api/match` (search), `/api/labs`, `/api/researcher/{id}` (+ `/network`),
  `/api/institution/{id}`, `/api/search` (autocomplete), `/api/mobility/summary | movers | sensitivity | world`,
  `/api/topics/trends`, `/api/eval`, `/api/eval/encoders`, `/api/pipeline`, `/api/presets`, `/api/stats`.
- DuckDB answers SQL over the Parquet files; MiniLM encodes the user's query; FAISS finds neighbours.
- Fixed a crash: PyTorch and FAISS each bring their own OpenMP library, so torch is loaded first and the duplicate is
  allowed.

### Step 13. Orchestration, notebooks and tests
- `pipeline.py`: runs stages in order (silver → gold → gold_asof → mobility → cohorts → embed → export → evaluate) and
  logs each run (time, status, row counts) to `runs.jsonl`.
- `flows/quarterly_refresh.py`: a **Prefect** flow to rerun the whole pipeline every quarter on the new snapshot.
- `notebooks/analytics_duckdb.ipynb`: ad hoc SQL analysis plus Delta time travel (executed with outputs).
- `notebooks/full_snapshot_databricks.py`: the same code on all 1,898 files on a cloud cluster.
- `tests/`: 9 automated tests that build a mini lakehouse from synthetic data and check every layer and the API
  (abstract order, unique IDs, no future leakage, valid features, cohort correctness, mobility detection, ranker,
  API end to end). All pass.

---

## Part 5. Full app walkthrough (every page, every feature)

Start: `./scripts/serve.sh`, then open **http://localhost:3000**.

### Top navigation bar (on every page)
- **SM logo**: back to home.
- Links: **Find supervisors**, **Mobility observatory**, **Topic trends**, **Methodology**.
- **Search box**: type a researcher's or university's name; autocomplete shows matches with flags; click to open their page.
- **★ Shortlist (n)**: your saved supervisors and the count.

### Page 1. Home (`/`)
- **Hero**: the headline and an explanation of what the tool ranks.
- **Big text box**: type interests, then "Find supervisors →" takes you to the matcher with your query.
- **Example chips**: one click runs a sample search (Urdu NLP, federated learning for medical imaging, IoT intrusion
  detection, robot RL).
- **Four stat cards** (live from the data): works scanned (71M), CS works (2.36M) and embedded (720k), researchers
  profiled (2.46M) and rankable supervisors, institutions · countries.
- **Pinned snapshot box**: which OpenAlex release and how many files were processed.
- **Three feature cards** linking to the matcher, the mobility observatory and topic trends.
- **"What this tool can and can't tell you"**: the honesty disclaimer.

### Page 2. Find supervisors (`/match`), the core feature
**Left panel (controls):**
1. **Your research interests**: free text, a statement of purpose or an abstract.
2. **"…and/or use your own papers"**: search your own name. If you have papers, the system adds your co-author network,
   uses your papers as part of the query, and **excludes people you already worked with**.
3. **Find supervisors** button.
4. **Ranking style presets:**
   - *Balanced*: fit first, then activity, mentorship, network.
   - *Pure topic fit*: only semantic similarity.
   - *Mentorship-focused*: boosts E (people who supervise early-career researchers).
   - *Pakistan-friendly*: boosts C (people already working with Pakistan-based researchers).
   - *Established labs*: boosts impact (h-index).
5. **Fine-tune weights**: 8 sliders, one per feature; hover a name to see its meaning.
6. **Filters:** only these countries; exclude countries (Pakistan excluded by default, since students apply abroad);
   minimum papers in the last 5 years; region for "regional ties" (Pakistan or South Asia); toggle "only people with
   early-career mentees"; **Apply**.

**Right panel (results):**
- **People / Labs tabs**, and **Export CSV** (downloads the ranked list).
- Each **result card**:
  - rank number, **name** (click for the profile), "check profile" badge if the author-quality filter flagged it,
  - flag, **institution** (click for the institution page) and country,
  - **topic chips** (their main topics),
  - **match score** and **topic fit %**,
  - **score breakdown bar**: coloured segments showing how much each feature contributed (transparency),
  - **stats**: papers in 5 years, mentees, h-index, and a **sparkline** of papers per year 2021–2026,
  - **"Why: their papers closest to your interests"**: the 3 most similar papers with similarity % and links (the evidence),
  - buttons: **☆ Shortlist**, **Compare** (tick up to 4), **Profile & network**, **OpenAlex ↗**.
- **Side-by-side comparison table**: appears when you tick 2+ people; compares every feature, papers, mentees,
  h-index, active since, main topics.
- **Labs tab**: universities ranked by group score (sum of their top 3 matching researchers' scores), with the number
  of matching researchers, recent papers, mentees, and their top people.

### Page 3. Researcher profile (`/researcher/[id]`)
- Header: name, OpenAlex ID, current institution and country, quality-flag warning if any, topic chips.
- Buttons: **Shortlist**, **✉ Draft outreach email** (a template that mentions their two most recent papers; you fill in
  your name and interest, then copy it), **OpenAlex ↗**.
- **6 KPI cards**: papers (5 years and total), h-index, citations, early-career mentees and share, Pakistan co-authors,
  topic shift %.
- **Publishing activity** bar chart (papers per year).
- **Career path** timeline (institution by year, built from affiliations), plus detected **international moves**.
- **Co-authorship network**: an interactive force-directed graph; colour = country, size = activity; click a node to open
  that person.
- **Research topics**: bars for all-time vs last 5 years.
- **Recent papers** with topic, author position and citations.
- **Frequent co-authors** with number of joint papers.
- **Similar researchers**: nearest neighbours in the FAISS index, with similarity %.

### Page 4. Institution (`/institution/[id]`)
- Name, type, country.
- KPIs: active CS researchers, author-papers 2021–25, **growth vs 2016–20**, number of researchers profiled.
- **Lab trajectory** area chart: researchers and papers per year. Is CS here growing?
- **Research strengths**: top topics of the last 5 years.
- **Researchers table**: name, main topic, papers, mentees, h-index.
- **Talent flows**: countries researchers arrived from and left for.

### Page 5. Mobility observatory (`/mobility`)
**Controls:** country selector (any country; Pakistan by default), persistence **≥1 / ≥2 / ≥3 years**, **author-quality
filter** toggle, "since" year.
- **KPI cards**: moves out, moves in, net flow, Pakistan-linked researchers, % who ever left (and how many returned).
- **World choropleth map**: destinations (Outflow) or sources (Inflow); darker = more researchers; Pakistan in amber;
  **click a country to switch to its view**.
- **Top destination / source countries** bar chart.
- **Flows over time**: bars for moved out vs moved in per year, plus a **net line**. Key finding: net flow turned
  **negative after 2021**, with outflow rising.
- **Sankey**: top 8 Pakistani universities → top 8 destination countries (COMSATS and NUST are the biggest sources).
- **Career stage at the move**: histogram of years since first paper; most move early (1–5 years in, i.e. PhD/postdoc age).
- **Who leaves, by field**: movers' main subfields.
- **What happened to Pakistan-linked researchers**: stayed / left / left and returned / joined from abroad.
- **Top destination institutions** and **Pakistani universities losing the most researchers** (clickable).
- **Recent movers** table: name, from, to, year, career year, field.
- **Sensitivity panel**: moves under each persistence rule, raw vs filtered, and the % removed by the filter.

### Page 6. Topic trends (`/topics`)
- **Worldwide / Pakistan-affiliated** toggle.
- **Line chart**: yearly trajectories of the 6 fastest-rising topics.
- **Rising topics table**: topic, subfield, papers 2020–22, papers 2023–25, growth ×. Click a topic to search
  supervisors for it.
- **Artifact filter**: only steady growth (no single year holding >60% of the recent papers, no sudden 8× spike),
  because OpenAlex sometimes relabels topics.

### Page 7. Shortlist (`/shortlist`)
- Everyone you starred (stored in your browser, no account).
- Per person: **status** (To research / Emailed / Replied / Interview / Not a fit) and **notes**.
- **Export CSV**; remove.

### Page 8. Methodology (`/methodology`)
- **Architecture** boxes (S3 → Bronze → Silver → Gold → Serving) and an orchestration note.
- **Data lineage** funnel: row counts at every layer (log-scaled bars).
- **Move-prediction benchmark**: bar chart with **error bars (95% CI)**, a full table (n, R@10 with CI, R@50, MRR,
  nDCG@10), toggles **All students / Pakistan-linked** and **Quality-filtered / Unfiltered**, the **tuned weights**,
  and the **boosted-model feature importance**.
- **Encoder comparison** table: SPECTER vs MiniLM.
- **Scalability benchmark**: chart of time vs input size plus a table including partitions and shuffle MB.
- **Limitations** list.

---

## Part 6. Numbers to memorise

| What | Number |
|---|---|
| OpenAlex snapshot | 464.8M works, 1,898 files, 744 GB, 2026-10-14 |
| Files streamed | 216 of 1,898 (15.3% of all works) |
| Works scanned | 71.1M |
| CS works in bronze | 2.76M |
| Silver works / authorships / citations | 2.36M / 6.05M / 25.5M |
| Researchers profiled | 2.46M |
| Papers embedded (MiniLM) | 720,823 |
| Supervisors in the FAISS index | 102,831 |
| International moves (≥ 2 yrs) | 50,310; 959 out of Pakistan |
| Pakistan-linked researchers | 18,967 |
| Test students / candidates | 1,541 / 79,200 |
| Recall@10: ours / TF-IDF / citations | 6.5% / 1.9% / 0.1% (3.3× TF-IDF) |
| MRR: ours / TF-IDF | 0.030 / 0.008 (3.8×) |
| Pakistan subset R@10 | 7.1% vs 0% |
| Full pipeline time (100%) | 923 s (silver 533 s + gold 391 s) |
| Search speed | ~0.4 s (first ~3 s) |
| Machine | Apple M1, 8 GB RAM; ~3 MB/s to S3 |

---

## Part 7. Likely viva questions and answers

**Q: Why is this a big-data problem?**
744 GB, hundreds of millions of records, nested semi-structured data, text, graph and time series, which needs joins
across millions of rows, plus quarterly refreshes. It doesn't fit in RAM and can't be processed by pandas on a laptop;
we needed Spark, columnar formats and streaming.

**Q: Why didn't you process the full 744 GB?**
Our connection to S3 was ~3 MB/s, so the full download would take ~60 hours. We streamed a seeded, size-weighted random
sample of 216 files (15.3% of all works, 71M works). The code is unchanged for the full data; the Databricks notebook runs it on all
1,898 files from a cluster in the same AWS region.

**Q: How do you know your sample is representative?**
Files were picked in a random order weighted by record count, so every work had roughly equal inclusion chance. The
scaling benchmark's prefixes are random samples too.

**Q: What is the lakehouse / why bronze-silver-gold?**
Separation of concerns: bronze = raw extract (re-processable), silver = cleaned and integrated (single source of
truth), gold = application-ready features. Each layer can be rebuilt from the previous one. Delta Lake adds
transactions, schema enforcement and versioning (time travel).

**Q: Why Delta Lake rather than plain Parquet?**
ACID writes (no half-written tables if a job crashes), versioning and time travel (compare quarterly refreshes, roll
back), schema evolution. Plain Parquet has none of those.

**Q: What problems did you face?**
(1) Java missing, so we installed it locally. (2) API quota, so we switched to the S3 snapshot. (3) Slow network, so we
used column pruning, streaming and sampling. (4) Spark out-of-memory on 8 GB, so we reduced parallelism to 4 tasks,
used smaller input splits and disk persistence. (5) A FAISS + PyTorch crash from the OpenMP conflict, fixed by load
order. (6) Topic relabelling artifacts, fixed with a steady-growth filter. (7) The laptop hibernated on low battery, so
we resumed the incremental embedding job.

**Q: How does the matching work?**
Text → MiniLM embedding → FAISS finds the nearest researcher profile vectors (recency-weighted averages of their
papers) → re-ranked with activity, mentorship, regional ties, impact, recency, citation and network features → shown
with a score breakdown and evidence papers.

**Q: Why embeddings instead of keyword search?**
Keywords miss synonyms and paraphrases ("Urdu NLP" vs "South Asian language processing"). Embeddings capture meaning.
Our evaluation shows dense MiniLM (3.1%) beats TF-IDF (1.9%), and the full ranker beats both.

**Q: How did you evaluate without labelled data?**
A historical move-prediction test: early-career researchers who moved institution and began publishing with a new
senior author. Using only data before 2023, can we retrieve that senior author? Weights were tuned on a 2020 cutoff and
tested on 2023, so there is no leakage.

**Q: 6.5% is low, isn't it?**
It's top-10 out of 79,200 candidates, versus 0.013% for random and 1.9% for keyword search, so 3.3× better. The
outcome also depends on funding, acceptance and replies, which no paper records. Many "misses" are good matches that
just weren't the person who said yes. The ceiling is limited by our 15% sample (pool upper bound 31%).

**Q: What is data leakage, and how did you avoid it?**
Using future information to predict the past. Gold features are recomputed "as of" each cutoff (only papers before
that year), cohorts are defined from pre-cutoff papers, and tuning used only the earlier cutoff.

**Q: Why is "last author" the supervisor?**
In computer science the convention is first author = student who did the work, last author = senior author or
supervisor. It's a proxy, and we state it as a limitation.

**Q: How do you detect brain drain?**
Each researcher's most frequent affiliation country per year; consecutive same-country years form runs; a change of
run is a move, counted only if the new country persists ≥ 2 active years. We report results with and without the
author-quality filter and under persistence 1/2/3 (sensitivity analysis).

**Q: Main mobility findings?**
Pakistan's net flow of CS researchers turned negative after ~2021, with outflow rising. The top destinations are Saudi
Arabia, China, the UK, Malaysia and Korea (the US is lower than people expect). Most moves happen 1–5 years after the
first paper. COMSATS and NUST are the largest sources. Some researchers return (brain circulation).

**Q: How did you handle author disambiguation errors?**
We flag likely over-merged profiles: more than 60 papers in a year, or more than 3 countries in a year. The quality
filter can be toggled in the app, and every result is shown both ways. We also require moves to persist, which removes
one-off errors.

**Q: Why FAISS / HNSW?**
Exact search compares the query with all 102,831 vectors; HNSW navigates a graph to find near-identical results in
milliseconds and scales to millions. For the evaluation we used exact search so the metrics aren't affected by the
approximation.

**Q: Why MiniLM over SPECTER?**
We tested both on the same 1,541 students. MiniLM was better after re-ranking (6.5% vs 5.5%) and dense-only (3.1% vs
1.6%), with equal retrieval (31.4% vs 31.7%), and it's ~7× faster on the laptop.

**Q: What does the gradient-boosted model add?**
It learns non-linear combinations of features from the 2020 cohort. It slightly beat the tuned linear model
(6.5% vs 5.8% R@10). Its feature importance shows network and citation signals matter most, then topic fit.

**Q: How does the system scale?**
Measured: 10× data → 5.6× time (sub-linear); shuffle grows linearly. On a cluster, Spark distributes the same code;
the S3 read is parallel per file; embeddings distribute via mapInPandas on GPUs.

**Q: How would it stay up to date?**
The Prefect flow reruns quarterly: re-pin the manifest, stream new files, rebuild silver/gold (new Delta versions),
embed only new papers (incremental), rebuild FAISS, re-evaluate.

**Q: Ethical considerations?**
Public bibliographic metadata only. Scores mean topic fit and activity, not quality or worth. Openings and funding are
explicitly not claimed. Flagged profiles are marked. No personal data is collected from users (the shortlist stays in
their browser).

**Q: What would you improve?**
The full snapshot on a cluster; data on who is taking students (crowdsourced or scraped lab openings); better
disambiguation using ORCID conflicts; more fields than CS; fine-tuning embeddings on the move-prediction task.

**Q: What is the difference between this and Google Scholar?**
Scholar searches papers. We rank people and labs for an applicant, using recency-weighted profiles, mentorship,
regional ties and the collaboration network, explain every score, and add the mobility analysis.

**Q: Where did the data cleaning happen?**
Silver: deduplication by ID, retraction and type filters, year bounds, abstract rebuild and whitespace cleanup, scope
flags, canonical institution IDs and country codes, author-quality flags.

---

## Part 8. Demo script (5 minutes)
1. **Home**: "71M papers scanned from the real OpenAlex snapshot, 2.36M CS papers, 2.46M researchers."
2. **Find supervisors**: click the Urdu NLP example → show the top result's score bar and "Why" papers → switch the
   preset to Mentorship-focused → open the Labs tab → tick 2 people → Compare.
3. **A researcher's profile**: network graph, career path (a detected move), draft email.
4. **Mobility**: KPIs → map → flows over time (net negative after 2021) → Sankey → sensitivity panel.
5. **Topic trends**: switch to Pakistan.
6. **Methodology**: lineage funnel → benchmark (6.5% vs 1.9% vs 0.1%) → scaling chart.
7. Close with limitations: sample not census, fit is not an opening, disambiguation noise is handled with filters.

## Part 9. Project files (if asked "show me the code")
| File | What it does |
|---|---|
| `src/supervisormatch/lake/bronze_extract.py` | S3 streaming extractor |
| `src/supervisormatch/lake/silver.py` | Spark cleaning → Delta |
| `src/supervisormatch/lake/gold.py` | features, graph, as-of cutoffs |
| `src/supervisormatch/lake/mobility.py` | moves and mobility aggregates |
| `src/supervisormatch/ml/embed.py` | MiniLM / SPECTER embeddings |
| `src/supervisormatch/ml/profiles.py` | researcher vectors + FAISS |
| `src/supervisormatch/ml/ranker.py` | two-stage ranking, 8 features |
| `src/supervisormatch/ml/cohort.py`, `evaluate.py` | benchmark |
| `src/supervisormatch/bench/scaling.py` | scaling benchmark |
| `src/supervisormatch/serving/api.py` | FastAPI backend |
| `src/supervisormatch/pipeline.py` | DAG runner |
| `flows/quarterly_refresh.py` | Prefect orchestration |
| `web/app/*` | the 8 website pages |
| `notebooks/*` | analytics + full-snapshot cluster notebook |
| `tests/*` | automated tests |

---

## Part 10. How Recall@10 is calculated (step by step)
1. **Test set:** researchers who started publishing 2017–2022 and in 2023–2025 published a first-author paper from a
   *new institution* with a *new senior (last) author*. That senior author is the correct answer (the target).
   1,541 students remain after filtering.
2. **Rank using only pre-2023 data:** student query vector from pre-2023 papers; all 79,200 candidates' profiles from
   pre-2023 papers; top 1,000 by retrieval score; re-ranked by the model; student and existing co-authors excluded.
3. **Rank of the true supervisor:** position of the first target in the list (or "not found").
4. **Recall@10 = students whose target rank ≤ 10 ÷ all students** = ~100 / 1,541 = **6.5%**.
5. **MRR** = average of 1/rank (0 if not found) = 0.030.
6. **95% CI:** bootstrap, resample students 1,000×, take the 2.5th and 97.5th percentiles → [5.3%, 7.8%].
7. Baselines (TF-IDF, citation count) are scored with the *same* students, candidates and rule.
8. Random = 10 / 79,200 = 0.013%.

Worked example: ranks 3, 25, none, 1, 140 → Recall@10 = 2/5 = 40%; MRR = (1/3 + 1/25 + 0 + 1 + 1/140)/5 = 0.276.

## Part 11. How each supervisor's score is calculated
**score = w1·fit + w2·A + w3·C + w4·E + w5·impact + w6·recency + w7·cites + w8·network** (all features 0–1)

| Feature | Calculation |
|---|---|
| fit | cosine(query vector, researcher profile vector); profile = recency-weighted mean of last-5-year paper vectors (half-life 2 years) |
| A | papers in last 5 years → percentile among candidates |
| C | distinct recent co-authors in Pakistan (or South Asia) → percentile |
| E | share of recent last-author papers led by an early-career first author × min(1, senior papers/5) |
| impact | dataset h-index → percentile |
| recency | 1 if published last year, falling to 0 after 3 years without papers |
| cites | applicant's references written by them ÷ 3 (max 1). Used in evaluation; 0 in the live app (references not in the serving snapshot) |
| network | share of applicant's co-authors who co-authored with them (2-hop), max 1; only with "use my papers" |

Balanced preset weights: fit 1.0, A 0.10, C 0.05, E 0.10, impact 0.05, recency 0.02, cites 0.20, network 0.10.
Other presets raise E (mentorship), C (Pakistan-friendly) or impact (established labs). Fit always dominates.
Evaluation-tuned weights: fit 1.0, network 0.39, cites 0.36, recency 0.32, A 0.23, impact 0.21, C 0.15, E 0.05.
Example (Paul Rayson, 0.88): 0.63 fit + 0.088 A + 0.05 C + 0.044 impact + 0.044 E + 0.018 recency ≈ 0.88.
Pipeline before scoring: eligibility (≥2 recent papers, ≥1 last-author) → FAISS top-2,000 (+ network) → filters → score.

## Part 12. The final paper (26 pages): structure
Abstract · 1 Introduction (+1.7 Contributions) · 2 Literature Review (21 papers, Table 1) · 3 Methodology (as
implemented) · 4 Implementation · 5 Results (5.1 data, 5.2 ranking, 5.3 encoders, 5.4 mobility, 5.5 scaling,
5.6 app) · 6 Discussion (objectives, accuracy, mobility, validity, ethics) · 7 Limitations & future work ·
8 Conclusion · 28 references. Deviations stated in the paper: laptop sample instead of a cluster (15.3% of works);
productivity/multi-country quality rules instead of the ORCID rule; benchmark on all students with the Pakistan
subset reported separately.

## Part 13. The Analysis dashboard (/analysis), what it shows
- **Key findings:** 6.5% Recall@10 (3.3× TF-IDF); Pakistan net negative since 2021; 54% of movers early-career;
  10× data → 5.6× time.
- **1 Data:** works per year (all vs in-scope), subfields, top topics, citation distribution (the top 1% of papers get
  **46%** of citations), team size (average authors rose from 2.0 in 2000 to 3.7 in 2025).
- **2 Researchers:** researchers and supervisors by country (China, US, India lead), largest institutions, activity and
  h-index distributions, mentorship (73.5% of supervisors have early-career mentees), only 4.8% have Pakistani
  co-authors (and which countries they are in), quality flags.
- **3 Network:** 2.07M nodes, 6.48M edges, mean 6.3 co-authors (median 4), heavy-tailed; 13% repeat collaborations.
- **4 Ranking:** full table with CIs, R@10/R@50 chart, feature importance and tuned weights, MiniLM vs SPECTER,
  robustness to the quality filter, Pakistan-subset toggle.
- **5 Mobility:** Pakistan yearly flows, destinations vs returnee origins, career stage, origin universities, fields,
  global net gainers (China +5,604) and losers (US −1,935), top corridors (US→China 4,339), sensitivity table.
- **6 Topics:** rising worldwide and in Pakistan, and Pakistan's share of CS output.
- **7 Scaling:** runtime vs size, shuffle volume, partition comparison, time per pipeline stage.
