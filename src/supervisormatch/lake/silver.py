"""Silver layer: clean, deduplicate and integrate bronze sources into Delta tables.

Sources
  bronze/works_snapshot/   streamed from the pinned OpenAlex snapshot (random sample of files)
  data/raw/works/*.gz      OpenAlex API pull: complete histories of Pakistan-linked researchers

Silver tables (Delta, LAKE_DIR/silver/)
  works          one row per work, abstract rebuilt, scope flags
  authorships    one row per (work, author, institution)
  citations      work -> referenced work edges
  author_quality per-author data-quality signals and the over-merge flag
"""
from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from .. import config

_named = T.StructType([T.StructField("id", T.StringType()), T.StructField("display_name", T.StringType())])
API_SCHEMA = T.StructType([
    T.StructField("id", T.StringType()),
    T.StructField("doi", T.StringType()),
    T.StructField("title", T.StringType()),
    T.StructField("publication_year", T.IntegerType()),
    T.StructField("publication_date", T.StringType()),
    T.StructField("language", T.StringType()),
    T.StructField("type", T.StringType()),
    T.StructField("cited_by_count", T.LongType()),
    T.StructField("abstract_inverted_index", T.MapType(T.StringType(), T.ArrayType(T.IntegerType()))),
    T.StructField("primary_topic", T.StructType([
        T.StructField("id", T.StringType()), T.StructField("display_name", T.StringType()),
        T.StructField("score", T.DoubleType()), T.StructField("subfield", _named),
        T.StructField("field", _named), T.StructField("domain", _named)])),
    T.StructField("authorships", T.ArrayType(T.StructType([
        T.StructField("author_position", T.StringType()),
        T.StructField("author", T.StructType([T.StructField("id", T.StringType()),
                                              T.StructField("display_name", T.StringType()),
                                              T.StructField("orcid", T.StringType())])),
        T.StructField("institutions", T.ArrayType(T.StructType([
            T.StructField("id", T.StringType()), T.StructField("display_name", T.StringType()),
            T.StructField("country_code", T.StringType()), T.StructField("type", T.StringType())]))),
        T.StructField("is_corresponding", T.BooleanType()),
    ]))),
])

ABSTRACT_SQL = """
  array_join(transform(
      array_sort(flatten(transform(map_entries(inv),
        e -> transform(e.value, p -> named_struct('p', p, 'w', e.key))))),
      x -> x.w), ' ')
"""
CS_FIELD = "https://openalex.org/fields/17"


def short(col):
    return F.regexp_extract(col, r"([A-Za-z]+\d+)$", 1)


def _common(df: DataFrame, source: str, abstract_map) -> DataFrame:
    """Project both sources onto one shape."""
    return df.select(
        short("id").alias("work_id"),
        F.lower(F.regexp_replace("doi", "^https://doi.org/", "")).alias("doi"),
        F.col("title"),
        F.col("publication_year").cast("int").alias("year"),
        F.col("publication_date").cast("string").alias("publication_date"),
        F.col("language"),
        F.col("type"),
        F.coalesce(F.col("cited_by_count").cast("long"), F.lit(0)).alias("cited_by_count"),
        (F.col("fwci").cast("double") if "fwci" in df.columns else F.lit(None).cast("double")).alias("fwci"),
        (F.col("is_retracted") if "is_retracted" in df.columns else F.lit(False)).alias("is_retracted"),
        F.col("primary_topic.field.id").alias("field_id"),
        short("primary_topic.id").alias("topic_id"),
        F.col("primary_topic.display_name").alias("topic_name"),
        F.regexp_extract("primary_topic.subfield.id", r"(\d+)$", 1).alias("subfield_id"),
        F.col("primary_topic.subfield.display_name").alias("subfield_name"),
        abstract_map.alias("inv"),
        F.col("authorships"),
        (F.transform("referenced_works", lambda x: short(x)) if "referenced_works" in df.columns
         else F.lit(None).cast("array<string>")).alias("refs"),
        F.lit(source).alias("source"),
        F.lit(1 if source == "snapshot" else 2).alias("source_rank"),
    )


def read_bronze(spark: SparkSession, lake: str, raw_api: str, max_seq=None) -> DataFrame:
    import glob
    parts = []
    if not glob.glob(f"{lake}/bronze/works_snapshot/*.parquet") and not lake.startswith(("s3", "dbfs")):
        snap = None
    else:
        snap = spark.read.option("mergeSchema", "true").option("pathGlobFilter", "*.parquet").parquet(f"{lake}/bronze/works_snapshot")
    if snap is not None and max_seq is not None:  # scaling benchmark: first k files of the pinned random order
        snap = snap.withColumn("_seq", F.regexp_extract(F.input_file_name(), r"seq=(\d+)", 1).cast("int")) \
                   .where(F.col("_seq") < max_seq).drop("_seq")
    inv_t = T.MapType(T.StringType(), T.ArrayType(T.IntegerType()))
    if snap is not None:
        parts.append(_common(snap, "snapshot", F.from_json("abstract_inverted_index", inv_t)))
    if raw_api and glob.glob(f"{raw_api}/works/*.gz"):
        api = spark.read.schema(API_SCHEMA).json(f"{raw_api}/works").where(F.col("id").isNotNull())
        api = api.withColumn("authorships", F.transform("authorships", lambda a: F.struct(
            a["author"].alias("author"), a["author_position"].alias("author_position"),
            a["is_corresponding"].alias("is_corresponding"),
            F.transform(a["institutions"], lambda i: F.struct(
                i["id"].alias("id"), i["display_name"].alias("display_name"),
                i["country_code"].alias("country_code"), i["type"].alias("type"))).alias("institutions"))))
        parts.append(_common(api, "api", F.col("abstract_inverted_index")))
    df = parts[0]
    for p in parts[1:]:
        df = df.unionByName(p, allowMissingColumns=True)
    return df


def build(spark: SparkSession, lake=None, raw_api=None, max_seq=None, write=True):
    lake = lake or config.LAKE_DIR
    raw_api = config.RAW_DIR if raw_api is None else raw_api
    now = __import__("datetime").date.today().year
    df = read_bronze(spark, lake, raw_api, max_seq)

    # Deduplicate on the persistent id: prefer the pinned snapshot record over the API copy.
    w = Window.partitionBy("work_id").orderBy("source_rank")
    df = (df.where((F.col("work_id") != "") & (F.col("field_id") == CS_FIELD))
            .withColumn("_rk", F.row_number().over(w)).where("_rk = 1").drop("_rk", "source_rank"))
    df = df.where(F.col("year").between(config.HISTORY_MIN_YEAR, now)
                  & ~F.coalesce("is_retracted", F.lit(False))
                  & ~F.coalesce(F.col("type"), F.lit("")).isin(config.EXCLUDED_TYPES))

    abstract = F.when(F.col("inv").isNotNull(), F.expr(ABSTRACT_SQL))
    df = df.withColumn("abstract", F.trim(F.regexp_replace(abstract, r"\s+", " "))) \
           .withColumn("title", F.trim(F.regexp_replace("title", r"<[^>]+>|\s+", " "))) \
           .withColumn("n_authors", F.size("authorships")) \
           .withColumn("has_abstract", F.coalesce(F.length("abstract") >= 200, F.lit(False))) \
           .withColumn("in_scope", (F.col("year") >= config.SCOPE_MIN_YEAR) & (F.coalesce(F.col("language"), F.lit("")) == "en")
                       & F.col("has_abstract")) \
           .persist(StorageLevel.DISK_ONLY)  # wide rows: keep the reused intermediate on disk

    works = df.select("work_id", "doi", "title", "abstract", "year", "publication_date", "language", "type",
                      "cited_by_count", "fwci", "topic_id", "topic_name", "subfield_id", "subfield_name",
                      "n_authors", F.size(F.coalesce("refs", F.array())).alias("n_refs"),
                      "has_abstract", "in_scope", "source")

    a = df.select("work_id", "year", "n_authors", F.posexplode("authorships").alias("pos", "au"))
    a = a.select(
        "work_id", "year", "n_authors",
        short("au.author.id").alias("author_id"),
        F.col("au.author.display_name").alias("author_name"),
        F.regexp_extract("au.author.orcid", r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", 1).alias("orcid"),
        F.col("au.author_position").alias("position"),
        F.coalesce("au.is_corresponding", F.lit(False)).alias("is_corresponding"),
        F.explode_outer("au.institutions").alias("inst"),
    ).where(F.col("author_id") != "")
    authorships = a.select(
        "work_id", "year", "n_authors", "author_id", "author_name", "orcid", "position", "is_corresponding",
        short("inst.id").alias("inst_id"), F.col("inst.display_name").alias("inst_name"),
        F.upper("inst.country_code").alias("country"), F.col("inst.type").alias("inst_type"),
    ).dropDuplicates(["work_id", "author_id", "inst_id"])

    citations = df.select(F.col("work_id").alias("citing"), F.explode("refs").alias("cited"), "year") \
                  .where(F.col("cited") != "")

    # --- data-quality signals per author (over-merged identities) ---------------
    per_year = authorships.groupBy("author_id", "year").agg(
        F.countDistinct("work_id").alias("n"), F.countDistinct("country").alias("n_countries"))
    quality = per_year.groupBy("author_id").agg(
        F.max("n").alias("max_works_per_year"), F.max("n_countries").alias("max_countries_same_year"))
    orcid = authorships.groupBy("author_id").agg(F.max(F.col("orcid") != "").alias("has_orcid"),
                                                 F.countDistinct("author_name").alias("n_names"))
    quality = quality.join(orcid, "author_id").withColumn(
        "flag_reason",
        F.when(F.col("max_works_per_year") > config.MAX_WORKS_PER_YEAR, "implausible productivity")
         .when(F.col("max_countries_same_year") > config.MAX_COUNTRIES_SAME_YEAR, "too many countries in one year"))
    quality = quality.withColumn("flagged", F.col("flag_reason").isNotNull())

    tables = {"works": (works, "year"), "authorships": (authorships, "year"),
              "citations": (citations, None), "author_quality": (quality, None)}
    if not write:
        return tables
    for name, (t, part) in tables.items():
        wr = t.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
        if part:
            wr = wr.partitionBy(part)
        wr.save(f"{lake}/silver/{name}")
    df.unpersist()
    counts = {n: spark.read.format("delta").load(f"{lake}/silver/{n}").count() for n in tables}
    print("[silver] " + "  ".join(f"{k}={v:,}" for k, v in counts.items()), flush=True)
    return counts
