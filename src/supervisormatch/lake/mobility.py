"""Gold mobility tables: international moves of every researcher, Pakistan in focus.

Method (after Akbaritabar, Theile & Zagheni 2024, modal affiliation country):
  1. Modal country per author per active year (most works; ties -> the country seen in
     the author's previous year, then alphabetical).
  2. Years without publications are bridged: runs are built over active years only,
     and the gap length before each move is kept so reporting lag can be filtered.
  3. A move = change of modal country between consecutive runs, counted only when the
     new run lasts >= min_persist active years (visiting stays and noise filtered out).
  4. Origin of a researcher = country of their first run. "Pakistan-origin" = holds a
     Pakistani affiliation before any move.
  5. Sensitivity: results are produced for min_persist in {1, 2, 3}, with and without
     the author-quality filter, so the effect of metadata noise is measurable.

Tables (LAKE_DIR/gold/mobility/): author_country_year, runs, moves (all countries),
plus small serving aggregates written as Parquet to SERVING_DIR/mobility/.
"""
from pathlib import Path

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

from .. import config


def build(spark: SparkSession, lake=None, serving=None, home=None):
    lake, home = lake or config.LAKE_DIR, home or config.HOME_COUNTRY
    serving = Path(serving or config.SERVING_DIR) / "mobility"
    serving.mkdir(parents=True, exist_ok=True)
    out = f"{lake}/gold/mobility"

    auth = spark.read.format("delta").load(f"{lake}/silver/authorships").where("country is not null and country != ''")
    quality = spark.read.format("delta").load(f"{lake}/silver/author_quality").select("author_id", "flagged")

    yc = auth.groupBy("author_id", "year", "country").agg(F.countDistinct("work_id").alias("n"))
    # previous-year country helps break ties (stability over flip-flopping)
    w_rank = Window.partitionBy("author_id", "year").orderBy(F.desc("n"), "country")
    cy = yc.withColumn("rk", F.row_number().over(w_rank)).where("rk = 1").select("author_id", "year", "country", "n")
    cy.write.format("delta").mode("overwrite").save(f"{out}/author_country_year")
    cy = spark.read.format("delta").load(f"{out}/author_country_year")

    # modal institution per author-year (for origin/destination institutions)
    w_inst = Window.partitionBy("author_id", "year", "country").orderBy(F.desc("n"), "inst_id")
    inst = auth.where("inst_id != ''").groupBy("author_id", "year", "country", "inst_id").agg(
        F.first("inst_name", ignorenulls=True).alias("inst_name"), F.countDistinct("work_id").alias("n")) \
        .withColumn("rk", F.row_number().over(w_inst)).where("rk = 1").drop("rk", "n")

    w = Window.partitionBy("author_id").orderBy("year")
    runs_src = cy.withColumn("changed", F.coalesce((F.lag("country").over(w) != F.col("country")).cast("int"), F.lit(0))) \
                 .withColumn("run_id", F.sum("changed").over(w.rowsBetween(Window.unboundedPreceding, 0)))
    runs = runs_src.groupBy("author_id", "run_id", "country").agg(
        F.min("year").alias("start_year"), F.max("year").alias("end_year"), F.count("*").alias("active_years"),
        F.sum("n").alias("works"))
    runs.write.format("delta").mode("overwrite").save(f"{out}/runs")
    runs = spark.read.format("delta").load(f"{out}/runs")

    first_year = cy.groupBy("author_id").agg(F.min("year").alias("first_year"))
    wr = Window.partitionBy("author_id").orderBy("run_id")
    moves = (runs.withColumn("from_country", F.lag("country").over(wr))
             .withColumn("from_end", F.lag("end_year").over(wr))
             .withColumn("from_active", F.lag("active_years").over(wr))
             .where(F.col("from_country").isNotNull())
             .select("author_id", "from_country", F.col("country").alias("to_country"),
                     F.col("start_year").alias("move_year"), "from_end", "from_active",
                     F.col("active_years").alias("to_active"),
                     (F.col("start_year") - F.col("from_end") - 1).alias("gap_years"))
             .join(first_year, "author_id")
             .withColumn("career_age", F.col("move_year") - F.col("first_year"))
             .join(quality, "author_id", "left").fillna(False, subset=["flagged"]))
    # origin / destination institution
    moves = (moves.join(inst.select("author_id", F.col("year").alias("from_end"), F.col("country").alias("from_country"),
                                    F.col("inst_id").alias("from_inst_id"), F.col("inst_name").alias("from_inst_name")),
                        ["author_id", "from_end", "from_country"], "left")
                  .join(inst.select("author_id", F.col("year").alias("move_year"), F.col("country").alias("to_country"),
                                    F.col("inst_id").alias("to_inst_id"), F.col("inst_name").alias("to_inst_name")),
                        ["author_id", "move_year", "to_country"], "left"))
    # main subfield of the mover (for "who leaves" breakdowns)
    works = spark.read.format("delta").load(f"{lake}/silver/works").select("work_id", "subfield_name")
    wsub = Window.partitionBy("author_id").orderBy(F.desc("n"))
    sub = auth.select("author_id", "work_id").distinct().join(works, "work_id").groupBy("author_id", "subfield_name") \
        .agg(F.count("*").alias("n")).withColumn("rk", F.row_number().over(wsub)).where("rk = 1") \
        .select("author_id", F.col("subfield_name").alias("main_subfield"))
    moves = moves.join(sub, "author_id", "left")
    moves.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{out}/moves")
    moves = spark.read.format("delta").load(f"{out}/moves").cache()

    def save(df, name):
        df.toPandas().to_parquet(serving / f"{name}.parquet", index=False)

    # --- serving aggregates (persistence 1..3, with/without quality filter) ------
    variants = []
    for persist in (1, 2, 3):
        for qf in (False, True):
            m = moves.where(F.col("to_active") >= persist)
            if qf:
                m = m.where(~F.col("flagged"))
            variants.append(m.withColumn("min_persist", F.lit(persist)).withColumn("quality_filter", F.lit(qf)))
    allv = variants[0]
    for v in variants[1:]:
        allv = allv.unionByName(v)
    allv = allv.cache()
    keys = ["min_persist", "quality_filter"]

    # bilateral country flows by year (any origin country -> explorer works for every country)
    save(allv.groupBy(*keys, "from_country", "to_country", "move_year")
         .agg(F.countDistinct("author_id").alias("researchers")), "country_flows")
    # institution-level flows touching Pakistan
    pk = allv.where((F.col("from_country") == home) | (F.col("to_country") == home))
    save(pk.groupBy(*keys, "from_country", "from_inst_id", "from_inst_name", "to_country", "to_inst_id", "to_inst_name")
         .agg(F.countDistinct("author_id").alias("researchers"),
              F.min("move_year").alias("first_move"), F.max("move_year").alias("last_move")), "pk_institution_flows")
    save(pk.groupBy(*keys, "from_country", "to_country", "career_age").agg(F.countDistinct("author_id").alias("researchers")),
         "pk_career_stage")
    save(pk.groupBy(*keys, "from_country", "to_country", "main_subfield").agg(F.countDistinct("author_id").alias("researchers")),
         "pk_subfields")

    # status of every researcher with a Pakistani affiliation (stayed / left / returned / came)
    linked = runs.where(F.col("country") == home).select("author_id").distinct()
    wfr = Window.partitionBy("author_id")
    status = (runs.join(linked, "author_id")
              .withColumn("first_run", F.min("run_id").over(wfr)).withColumn("last_run", F.max("run_id").over(wfr))
              .groupBy("author_id").agg(
                  F.max(F.when(F.col("run_id") == F.col("first_run"), F.col("country"))).alias("first_country"),
                  F.max(F.when(F.col("run_id") == F.col("last_run"), F.col("country"))).alias("current_country"),
                  F.max(F.when((F.col("country") != home) & (F.col("run_id") > F.col("first_run")), 1).otherwise(0)).alias("went_abroad"),
                  F.count("*").alias("n_runs"))
              .withColumn("status",
                          F.when((F.col("first_country") == home) & (F.col("current_country") == home) & (F.col("n_runs") > 1), "left and returned")
                          .when((F.col("first_country") == home) & (F.col("current_country") == home), "stayed in Pakistan")
                          .when(F.col("first_country") == home, "left Pakistan")
                          .when(F.col("current_country") == home, "joined Pakistan from abroad")
                          .otherwise("abroad, passed through Pakistan"))
              .join(quality, "author_id", "left").fillna(False, subset=["flagged"]))
    save(status.groupBy("status", "flagged", "current_country").agg(F.count("*").alias("researchers")), "pk_status")

    # notable movers (for the "people" table), quality-filtered, persistence 2
    feats = f"{lake}/gold/as_of={__import__('datetime').date.today().year + 1}/researcher_features"
    m2 = moves.where((F.col("to_active") >= 2) & (F.col("from_country") == home) & (F.col("to_country") != home))
    try:
        rf = spark.read.format("delta").load(feats).select("author_id", "author_name", "h_index", "cur_inst_name",
                                                            "cur_country", "n_recent")
        m2 = m2.join(rf, "author_id", "left")
    except Exception:
        pass
    save(m2, "pk_movers")

    n_moves = moves.where("to_active >= 2").count()
    n_pk_out = moves.where((F.col("to_active") >= 2) & (F.col("from_country") == home)).count()
    print(f"[mobility] moves(persist>=2)={n_moves:,}  from {home}={n_pk_out:,}", flush=True)
    moves.unpersist()
    allv.unpersist()
