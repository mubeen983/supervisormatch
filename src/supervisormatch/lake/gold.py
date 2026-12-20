"""Gold layer: researcher features, graphs and analytics tables.

Every feature is computed *as of* a cutoff year (only works with year < as_of are visible).
The serving index uses as_of = current year + 1 (all data); the evaluation builds the same
tables at earlier cutoffs so the ranker never sees the future (strict chronological split).

Gold tables (Delta, LAKE_DIR/gold/<as_of>/)
  researcher_features  activity A, regional collaboration C, early-career share E, impact,
                       topic shift, current affiliation, quality flag
  researcher_topics    author x topic counts (all-time and recent)
  coauthor_edges       undirected weighted co-authorship graph (a < b)
  work_authors         work -> author (for evidence papers and citation features)
Analytics (as_of = all data only)
  institution_year     papers / active researchers per institution-year (lab trajectories)
  topic_trends         works per topic-year, globally and for Pakistan
"""
import datetime
import json
from pathlib import Path

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

from .. import config


def load(spark, lake, name):
    return spark.read.format("delta").load(f"{lake}/silver/{name}")


def build(spark: SparkSession, as_of: int = None, lake=None, analytics=None):
    lake = lake or config.LAKE_DIR
    now = datetime.date.today().year
    as_of = as_of or now + 1
    analytics = (as_of > now) if analytics is None else analytics
    recent_from, last = as_of - 5, as_of - 1
    out = f"{lake}/gold/as_of={as_of}"

    works = load(spark, lake, "works").where(F.col("year") < as_of)
    auth = load(spark, lake, "authorships").where(F.col("year") < as_of)
    quality = load(spark, lake, "author_quality")

    # one row per (work, author)
    wa = auth.groupBy("work_id", "year", "author_id", "position", "n_authors").agg(
        F.first("author_name", ignorenulls=True).alias("author_name"),
        F.max("is_corresponding").alias("is_corresponding"),
        F.collect_set("country").alias("countries"),
    ).cache()
    first_year = wa.groupBy("author_id").agg(F.min("year").alias("first_year"))
    recent = F.col("year") >= recent_from

    # --- current affiliation: modal institution in the latest active year -------
    iy = auth.where(F.col("inst_id") != "").groupBy("author_id", "year", "inst_id").agg(
        F.first("inst_name", ignorenulls=True).alias("inst_name"),
        F.first("country", ignorenulls=True).alias("country"),
        F.first("inst_type", ignorenulls=True).alias("inst_type"),
        F.countDistinct("work_id").alias("n"))
    wcur = Window.partitionBy("author_id").orderBy(F.desc("year"), F.desc("n"), "inst_id")
    current = iy.withColumn("rk", F.row_number().over(wcur)).where("rk = 1").select(
        "author_id", F.col("inst_id").alias("cur_inst_id"), F.col("inst_name").alias("cur_inst_name"),
        F.col("country").alias("cur_country"), F.col("inst_type").alias("cur_inst_type"),
        F.col("year").alias("cur_inst_year"))

    # --- activity and impact ---------------------------------------------------
    wc = wa.join(works.select("work_id", "cited_by_count", "fwci", "in_scope"), "work_id")
    wh = Window.partitionBy("author_id").orderBy(F.desc("cited_by_count"))
    h = wc.withColumn("rank", F.row_number().over(wh)).where(F.col("cited_by_count") >= F.col("rank")) \
          .groupBy("author_id").agg(F.max("rank").alias("h_index"))
    per_year = wa.where(recent).groupBy("author_id", "year").agg(F.countDistinct("work_id").alias("n"))
    yearly = per_year.groupBy("author_id").agg(
        F.map_from_entries(F.collect_list(F.struct("year", "n"))).alias("works_by_year"))
    stats = wc.groupBy("author_id").agg(
        F.first("author_name", ignorenulls=True).alias("author_name"),
        F.countDistinct("work_id").alias("n_works"),
        F.countDistinct(F.when(recent, F.col("work_id"))).alias("n_recent"),
        F.countDistinct(F.when(recent & F.col("in_scope"), F.col("work_id"))).alias("n_recent_scope"),
        F.sum("cited_by_count").alias("citations"),
        F.sum(F.when(recent, F.col("cited_by_count")).otherwise(0)).alias("citations_recent"),
        F.avg(F.when(recent, F.col("fwci"))).alias("fwci_recent"),
        F.max("year").alias("last_year"),
        F.sum(F.when(recent & (F.col("position") == "last"), 1).otherwise(0)).alias("n_last_author_recent"),
        F.sum(F.when(recent & F.col("is_corresponding"), 1).otherwise(0)).alias("n_corresponding_recent"),
    )

    # --- E: early-career share on the researcher's recent senior-author papers ----
    small = wa.where(F.col("n_authors") <= config.MAX_AUTHORS_PER_WORK)
    firsts = small.where(F.col("position") == "first").join(first_year, "author_id") \
        .select("work_id", F.col("author_id").alias("first_author"),
                ((F.col("year") - F.col("first_year")) < config.EARLY_CAREER_YEARS).alias("early"))
    senior = small.where(recent & (F.col("position") == "last")).select("work_id", "author_id")
    e = senior.join(firsts, "work_id").where(F.col("first_author") != F.col("author_id")).groupBy("author_id").agg(
        F.avg(F.col("early").cast("double")).alias("early_career_share"),
        F.countDistinct(F.when(F.col("early"), F.col("first_author"))).alias("n_mentees_recent"))

    # --- C: collaboration with researchers based in the applicant's region -------
    l, r = small.select("work_id", "year", "author_id", "countries").alias("l"), \
        small.select("work_id", F.col("author_id").alias("co"), F.col("countries").alias("co_countries")).alias("r")
    pairs = l.join(r, "work_id").where(F.col("author_id") != F.col("co"))
    reg = {}
    for name, cc in config.REGIONS.items():
        key = name.lower().replace(" ", "_")
        has = F.arrays_overlap("co_countries", F.array(*[F.lit(c) for c in cc]))
        reg[key] = (has, cc)
    rp = pairs.where(F.col("year") >= recent_from)
    c = rp.groupBy("author_id").agg(*[
        x for key, (has, _) in reg.items() for x in (
            F.countDistinct(F.when(has, F.col("co"))).alias(f"collab_{key}_people"),
            F.countDistinct(F.when(has, F.col("work_id"))).alias(f"collab_{key}_works"))])

    # --- co-authorship graph (all years < as_of) ----------------------------------
    edges = pairs.where(F.col("author_id") < F.col("co")).groupBy(
        F.col("author_id").alias("a"), F.col("co").alias("b")).agg(
        F.countDistinct("work_id").alias("weight"), F.min("year").alias("first_year"), F.max("year").alias("last_year"))

    # --- topics and topic shift ------------------------------------------------------
    at = wa.join(works.select("work_id", "topic_id", "topic_name", "subfield_name"), "work_id").where("topic_id != ''")
    topics = at.groupBy("author_id", "topic_id", "topic_name", "subfield_name").agg(
        F.countDistinct("work_id").alias("n_works"),
        F.countDistinct(F.when(recent, F.col("work_id"))).alias("n_recent"),
        F.countDistinct(F.when(F.col("year").between(as_of - 10, recent_from - 1), F.col("work_id"))).alias("n_prev"),
        F.max("year").alias("last_year"))
    shift = topics.groupBy("author_id").agg(
        F.try_divide(F.sum(F.col("n_recent") * F.col("n_prev")),
                     F.sqrt(F.sum(F.col("n_recent") ** 2)) * F.sqrt(F.sum(F.col("n_prev") ** 2))).alias("_cos"))
    shift = shift.select("author_id", (1 - F.col("_cos")).alias("topic_shift"))  # null if no history in one window
    wtop = Window.partitionBy("author_id").orderBy(F.desc("n_recent"), F.desc("n_works"))
    top_topics = topics.withColumn("rk", F.row_number().over(wtop)).where("rk <= 5").groupBy("author_id").agg(
        F.collect_list(F.struct("rk", "topic_name", "subfield_name", "n_works", "n_recent")).alias("top_topics"))

    feats = (stats.join(first_year, "author_id").join(h, "author_id", "left").join(e, "author_id", "left")
             .join(c, "author_id", "left").join(shift, "author_id", "left").join(top_topics, "author_id", "left")
             .join(yearly, "author_id", "left").join(current, "author_id", "left")
             .join(quality.select("author_id", "flagged", "flag_reason", "has_orcid"), "author_id", "left")
             .fillna(0, subset=["h_index", "n_mentees_recent"] +
                     [f"collab_{k}_{s}" for k in reg for s in ("people", "works")])
             .withColumn("career_years", F.lit(last) - F.col("first_year") + 1)
             .withColumn("activity", F.col("n_recent") / 5.0)  # A: papers per year over the window
             .withColumn("is_candidate", (F.col("n_recent") >= config.MIN_RECENT_WORKS)
                         & (F.col("n_last_author_recent") >= 1)))

    tables = {
        "researcher_features": feats,
        "researcher_topics": topics,
        "coauthor_edges": edges,
        "work_authors": wa.select("work_id", "author_id", "position", "year"),
    }
    if analytics:
        tables["author_institution_year"] = iy
        tables["institution_year"] = iy.groupBy("inst_id", "year").agg(
            F.first("inst_name", ignorenulls=True).alias("inst_name"),
            F.first("country", ignorenulls=True).alias("country"),
            F.first("inst_type", ignorenulls=True).alias("inst_type"),
            F.sum("n").alias("author_works"), F.countDistinct("author_id").alias("researchers"))
        inst_works = auth.where("inst_id != ''").select("inst_id", "work_id").distinct()
        tables["institution_topics"] = inst_works.join(
            works.where(F.col("year") >= recent_from).select("work_id", "topic_name", "subfield_name"), "work_id") \
            .groupBy("inst_id", "topic_name", "subfield_name").agg(F.count("*").alias("n_works"))
        pk_works = auth.where(F.col("country") == "PK").select("work_id").distinct().withColumn("pk", F.lit(True))
        tables["topic_trends"] = works.join(pk_works, "work_id", "left").groupBy(
            "topic_id", "topic_name", "subfield_name", "year").agg(
            F.count("*").alias("works"), F.sum(F.coalesce(F.col("pk").cast("int"), F.lit(0))).alias("pk_works"))

    for name, t in tables.items():
        t.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{out}/{name}")
    wa.unpersist()
    f = spark.read.format("delta").load(f"{out}/researcher_features")
    n, cand = f.count(), f.where("is_candidate").count()
    meta = {"as_of": as_of, "recent_from": recent_from, "researchers": n, "candidates": cand,
            "built_at": datetime.datetime.now().isoformat(timespec="seconds")}
    Path(out).mkdir(parents=True, exist_ok=True)
    Path(f"{out}/_gold_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"[gold as_of={as_of}] researchers={n:,} candidates={cand:,}", flush=True)
    return meta
