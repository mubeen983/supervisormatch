# Databricks notebook source
# MAGIC %md
# MAGIC # SupervisorMatch: full OpenAlex snapshot on a cluster
# MAGIC
# MAGIC The laptop build streams a random sample of snapshot files. This notebook runs the
# MAGIC **same** silver/gold/mobility code over all 1,898 files (744 GB of Parquet) by reading
# MAGIC S3 directly from a cluster in `us-east-1` (the bucket's region; no egress cost, no AWS
# MAGIC account needed to read it).
# MAGIC
# MAGIC Suggested cluster: 8 x i3.xlarge (or Dataproc / EMR equivalent), DBR 16+, Delta built in.
# MAGIC Attach the repo (`Repos`) so `src/` is importable.

# COMMAND ----------
import sys, os
sys.path.insert(0, "/Workspace/Repos/<you>/BigDataProject/src")
LAKE = "dbfs:/supervisormatch/lake"          # or s3://<your-bucket>/supervisormatch/lake
os.environ["SM_LAKE"] = LAKE
os.environ["SM_RAW"] = ""                     # no API source on the cluster

from pyspark.sql import functions as F

# COMMAND ----------
# MAGIC %md ## Bronze: column-pruned, predicate-filtered read of the whole snapshot
# MAGIC Spark's Parquet reader prunes nested columns natively, so only the needed leaves are read.

# COMMAND ----------
cols = ["id", "doi", "title", "publication_year", "publication_date", "language", "type", "cited_by_count", "fwci",
        "referenced_works_count", "is_retracted", "primary_topic", "authorships", "referenced_works",
        "abstract_inverted_index"]
works = (spark.read.parquet("s3://openalex/data/parquet/works/")
         .select(*cols)
         .where(F.col("primary_topic.field.id") == "https://openalex.org/fields/17"))
# keep only the authorship / institution leaves the pipeline uses
works = works.withColumn("authorships", F.transform("authorships", lambda a: F.struct(
    F.struct(a["author"]["id"].alias("id"), a["author"]["display_name"].alias("display_name"),
             a["author"]["orcid"].alias("orcid")).alias("author"),
    a["author_position"].alias("author_position"), a["is_corresponding"].alias("is_corresponding"),
    F.transform(a["institutions"], lambda i: F.struct(i["id"].alias("id"), i["display_name"].alias("display_name"),
                                                      i["country_code"].alias("country_code"), i["type"].alias("type"))).alias("institutions"))))
works.write.mode("overwrite").parquet(f"{LAKE}/bronze/works_snapshot")

# COMMAND ----------
# MAGIC %md ## Silver, gold (three cutoffs), mobility, evaluation cohorts

# COMMAND ----------
from supervisormatch.lake import silver, gold, mobility
from supervisormatch.ml import cohort

silver.build(spark, lake=LAKE, raw_api="")
for as_of in (None, 2020, 2023):
    gold.build(spark, as_of=as_of, lake=LAKE)
mobility.build(spark, lake=LAKE, serving="/dbfs/supervisormatch/serving")
for T in (2020, 2023):
    cohort.build(spark, T, lake=LAKE)

# COMMAND ----------
# MAGIC %md ## Embeddings at scale (GPU cluster)
# MAGIC Distributed with `mapInPandas`; each executor loads the encoder once.

# COMMAND ----------
import pandas as pd

def encode(batches):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cuda")
    for b in batches:
        v = m.encode((b["title"].fillna("") + ". " + b["abstract"].fillna("")).tolist(), batch_size=256,
                     normalize_embeddings=True)
        yield pd.DataFrame({"work_id": b["work_id"], "vector": list(v.astype("float32"))})

w = spark.read.format("delta").load(f"{LAKE}/silver/works").where("in_scope").select("work_id", "title", "abstract")
w.repartition(256).mapInPandas(encode, "work_id string, vector array<float>") \
 .write.format("delta").mode("overwrite").save(f"{LAKE}/gold/embeddings_minilm")
