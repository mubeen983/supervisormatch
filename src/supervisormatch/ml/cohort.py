"""Historical move-prediction cohort, extracted with Spark (report section 3.8).

For a cutoff year T and horizon H:
  student  first paper in [T-6, T-1] (early career), at least one first-author in-scope
           paper before T (this is all the ranker may see)
  target   a senior (last) author L on a first-author paper of the student published in
           [T, T+H-1] from a different institution than the student's pre-T institution,
           where L never co-authored with the student before T.
The ranker must retrieve L using only pre-T data. Output: LAKE_DIR/gold/eval/cohort_T=<T>.
"""
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

from .. import config


def build(spark: SparkSession, T: int, horizon=3, lake=None, home=None):
    lake, home = lake or config.LAKE_DIR, home or config.HOME_COUNTRY
    auth = spark.read.format("delta").load(f"{lake}/silver/authorships")
    works = spark.read.format("delta").load(f"{lake}/silver/works").select("work_id", "in_scope")
    cites = spark.read.format("delta").load(f"{lake}/silver/citations")

    wa = auth.groupBy("work_id", "year", "author_id", "position", "n_authors").agg(
        F.collect_set("inst_id").alias("insts"), F.collect_set("country").alias("countries"))
    first = wa.groupBy("author_id").agg(F.min("year").alias("first_year"))
    pre = wa.where(F.col("year") < T)

    pre_first_scope = (pre.where(F.col("position") == "first").join(works.where("in_scope"), "work_id")
                       .groupBy("author_id").agg(F.collect_set("work_id").alias("pre_first_works")))
    pre_all = pre.groupBy("author_id").agg(
        F.collect_set("work_id").alias("pre_works"),
        F.max(F.array_contains("countries", home).cast("int")).alias("pk_pre"),
        F.max("year").alias("last_pre_year"))
    # modal institution in the student's last pre-T year
    inst_y = pre.select("author_id", "year", F.explode("insts").alias("inst_id")).where("inst_id != ''") \
                .groupBy("author_id", "year", "inst_id").count()
    w = Window.partitionBy("author_id").orderBy(F.desc("year"), F.desc("count"))
    pre_inst = inst_y.withColumn("rk", F.row_number().over(w)).where("rk = 1") \
                     .select("author_id", F.col("inst_id").alias("pre_inst"))

    students = (first.where(F.col("first_year").between(T - 6, T - 1))
                .join(pre_first_scope, "author_id").join(pre_all, "author_id").join(pre_inst, "author_id", "left"))

    co_pre = pre.where(F.col("n_authors") <= config.MAX_AUTHORS_PER_WORK).select("work_id", "author_id")
    prior = co_pre.alias("x").join(co_pre.alias("y"), "work_id").where(F.col("x.author_id") != F.col("y.author_id")) \
                  .select(F.col("x.author_id").alias("student"), F.col("y.author_id").alias("senior")).distinct()

    post = wa.where(F.col("year").between(T, T + horizon - 1) & (F.col("n_authors") <= config.MAX_AUTHORS_PER_WORK))
    sf = post.where(F.col("position") == "first").select("work_id", "year", F.col("author_id").alias("student"),
                                                         F.col("insts").alias("s_insts"), F.col("countries").alias("s_countries"))
    sl = post.where(F.col("position") == "last").select("work_id", F.col("author_id").alias("senior"))
    pairs = sf.join(sl, "work_id").where(F.col("student") != F.col("senior"))
    pairs = pairs.join(students.select(F.col("author_id").alias("student"), "pre_inst"), "student")
    pairs = pairs.where(F.col("pre_inst").isNotNull() & (F.size("s_insts") > 0)
                        & ~F.array_contains("s_insts", F.col("pre_inst")))
    pairs = pairs.join(prior, ["student", "senior"], "left_anti")
    targets = pairs.groupBy("student").agg(
        F.collect_set("senior").alias("targets"), F.min("year").alias("move_year"),
        F.first("s_countries").alias("dest_countries"))

    refs = cites.where(F.col("year") < T).select(F.col("citing").alias("work_id"), "cited")
    stu_refs = pre.select("author_id", "work_id").join(refs, "work_id").groupBy("author_id") \
                  .agg(F.collect_set("cited").alias("pre_refs"))
    cohort = (targets.join(students.withColumnRenamed("author_id", "student"), "student")
              .join(stu_refs.withColumnRenamed("author_id", "student"), "student", "left")
              .withColumn("pk", F.col("pk_pre") == 1)
              .select("student", "targets", "move_year", "dest_countries", "pk", "pre_first_works", "pre_works",
                      "pre_refs", "pre_inst", "first_year"))
    out = f"{lake}/gold/eval/cohort_T={T}"
    cohort.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(out)
    c = spark.read.format("delta").load(out)
    n, npk = c.count(), c.where("pk").count()
    print(f"[cohort T={T}] students={n:,} (Pakistan-linked {npk:,})", flush=True)
    return n
