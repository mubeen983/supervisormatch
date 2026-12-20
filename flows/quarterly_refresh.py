"""Quarterly refresh flow (report section 3.7, orchestration).

OpenAlex publishes a new snapshot roughly every quarter. This Prefect flow re-pins the
manifest, streams new bronze files, rebuilds silver/gold Delta tables (new Delta versions,
so the previous quarter stays queryable with time travel), embeds only new works, rebuilds
the FAISS index and re-runs the evaluation.

  pip install prefect
  python flows/quarterly_refresh.py            # run once
  prefect deploy flows/quarterly_refresh.py:refresh --cron "0 3 1 1,4,7,10 *"

Without Prefect, the same DAG runs with:  python -m supervisormatch.pipeline
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from prefect import flow, task  # noqa: E402

from supervisormatch import pipeline  # noqa: E402


@task(retries=2, retry_delay_seconds=300)
def run_stage(stage: str, extra: list[str] | None = None):
    pipeline.main(["--stages", stage, *(extra or [])])


@flow(name="supervisormatch-quarterly-refresh", log_prints=True)
def refresh(bronze_files: int = 250, models: str = "minilm"):
    run_stage("bronze", ["--bronze-files", str(bronze_files)])
    for s in ["silver", "gold", "gold_asof", "mobility", "cohorts"]:
        run_stage(s)
    run_stage("embed", ["--models", models])
    run_stage("export")
    run_stage("evaluate", ["--models", models])


if __name__ == "__main__":
    refresh()
