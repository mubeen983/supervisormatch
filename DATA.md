# Data for SupervisorMatch

The data is **not included in this zip** (≈6 GB). It is published openly (CC0) at:

## 🔗 https://huggingface.co/datasets/mubeen3434/supervisormatch-data

Browse it in the web page above, or download everything with:

```bash
pip install -U huggingface_hub
hf download mubeen3434/supervisormatch-data --repo-type dataset --local-dir supervisormatch-data
```

(No account is needed; it is a public dataset. Individual files can also be downloaded from the "Files" tab.)

## What is in the dataset

| Folder | Contents | Rows |
|---|---|---|
| `bronze/` | Raw CS works streamed from 216 of 1,898 OpenAlex snapshot files (71.1M works scanned) | 2,759,842 |
| `raw_api_sample/` | OpenAlex API histories of 800 Pakistan-linked authors | ≈36k |
| `silver/` | works (with abstracts), authorships, citations, author-quality flags | 2.36M / 6.05M / 25.5M / 2.46M |
| `gold/as_of=2027, 2023, 2020/` | researcher features, co-authorship edges, topics, work-author links, institution and topic trends | 2.46M researchers |
| `gold/mobility/` | modal country per author-year, runs, international moves | 121,914 moves |
| `gold/eval/` | move-prediction cohorts (2020, 2023) | 2,726 / 4,022 |
| `embeddings/` | MiniLM (720,823 works) and SPECTER (evaluation subset) vectors | |
| `serving/` | snapshot used by the app: Parquet, FAISS index, results, `analysis.json` | |
| `meta/` | snapshot pin, manifest, bronze extraction log, pipeline run log | |
| `cloud_api/` | serving tables re-sorted by author id for the always-on web API (read with HTTP range requests) | |

The Delta Lake tables are published as plain Parquet (latest version), readable with pandas, DuckDB or Spark.

## Run the app with the published data (no pipeline run needed)

After downloading, copy two folders into this project:

```bash
mkdir -p data/lake/gold
cp -R supervisormatch-data/serving data/serving
cp -R supervisormatch-data/embeddings data/lake/gold/embeddings
```

Then follow the README: create the Python environment, `cd web && npm install`, and run `./scripts/serve.sh`
(app at http://localhost:3000).

## Re-create the data from scratch

The data can be regenerated from the public OpenAlex snapshot with the pipeline in this project:

```bash
PYTHONPATH=src .venv/bin/python -m supervisormatch.lake.bronze_extract --files 250 --workers 3 --hours 4.5
PYTHONPATH=src .venv/bin/python -m supervisormatch.pipeline --models minilm,specter
PYTHONPATH=src .venv/bin/python -m supervisormatch.bench.scaling
```

Source: OpenAlex snapshot 2026-10-14 (`s3://openalex/data/parquet/works/`), CC0 licence.
