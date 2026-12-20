"""Build a complete mini lakehouse from synthetic data once per test session.

The environment is set before any supervisormatch import, so every module writes to a
temporary directory and the real lake is never touched.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="sm-test-"))
os.environ.update(SM_RAW=str(TMP / "raw"), SM_LAKE=str(TMP / "lake"), SM_SERVING=str(TMP / "serving"),
                  SM_SHUFFLE="4", SM_DRIVER_MEMORY="2g", KMP_DUPLICATE_LIB_OK="TRUE")
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

import torch  # noqa: E402,F401  (load before faiss)


@pytest.fixture(scope="session")
def lake():
    subprocess.run([sys.executable, str(ROOT / "scripts/make_synthetic.py"), "--out", str(TMP / "raw"),
                    "--works", "2500", "--authors", "220"], check=True)
    from supervisormatch.lake import gold, mobility, silver
    from supervisormatch.ml import cohort, embed
    from supervisormatch.serving import export
    from supervisormatch.spark import get_spark
    spark = get_spark("tests")
    silver.build(spark)
    gold.build(spark)
    for T in (2020, 2023):
        gold.build(spark, as_of=T)
        cohort.build(spark, T)
    mobility.build(spark)
    embed.run("minilm", device="cpu")
    export.run()
    yield {"spark": spark, "dir": TMP}
    spark.stop()
