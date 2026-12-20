"""Spark session with Delta Lake enabled (local, or on a cluster via SM_SPARK_MASTER)."""
import os
import sys

from pyspark.sql import SparkSession

from . import config


def _local_jdk():
    """Use the project-local JDK in .jdk/ if JAVA_HOME is unset."""
    if os.environ.get("JAVA_HOME"):
        return
    for home in sorted((config.ROOT / ".jdk").glob("jdk-*")):
        mac = home / "Contents" / "Home"
        os.environ["JAVA_HOME"] = str(mac if mac.exists() else home)


def get_spark(app="SupervisorMatch", shuffle_partitions=None) -> SparkSession:
    _local_jdk()
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    from delta import configure_spark_with_delta_pip

    builder = (
        SparkSession.builder.appName(app)
        .master(config.SPARK_MASTER)
        .config("spark.driver.memory", config.SPARK_DRIVER_MEMORY)
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions or os.environ.get("SM_SHUFFLE", "64")))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.files.maxPartitionBytes", os.environ.get("SM_MAX_PARTITION_BYTES", "32m"))
        .config("spark.local.dir", str(config.ROOT / "data" / "spark-tmp"))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.databricks.delta.schema.autoMerge.enabled", "true")
        .config("spark.sql.parquet.mergeSchema", "true")
    )
    if config.LAKE_DIR.startswith("s3"):
        builder = builder.config("spark.hadoop.fs.s3a.aws.credentials.provider",
                                 "com.amazonaws.auth.DefaultAWSCredentialsProviderChain")
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark
