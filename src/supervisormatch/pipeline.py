"""Pipeline DAG: bronze -> silver -> gold (+ as-of cutoffs) -> mobility -> cohorts -> embeddings
-> serving export (FAISS) -> evaluation. Every run is logged to LAKE_DIR/_meta/runs.jsonl.

  python -m supervisormatch.pipeline                     # everything after bronze
  python -m supervisormatch.pipeline --stages silver,gold
  python -m supervisormatch.pipeline --stages bronze --bronze-files 250

Stages run in dependency order; a failure stops downstream stages. The same entry point is
wrapped by the Prefect flow in flows/quarterly_refresh.py for scheduled quarterly refreshes.
"""
import argparse
import datetime
import json
import time
import traceback
import uuid
from pathlib import Path

from . import config

ORDER = ["bronze", "silver", "gold", "gold_asof", "mobility", "cohorts", "embed", "export", "evaluate"]
T_VAL, T_TEST = 2020, 2023


def _spark():
    from .spark import get_spark
    return get_spark()


def stage_bronze(ctx):
    import sys
    from .lake import bronze_extract
    sys.argv = ["bronze", "--files", str(ctx.get("bronze_files", 250)), "--hours", str(ctx.get("bronze_hours", 4.5))]
    bronze_extract.main()


def stage_silver(ctx):
    from .lake import silver
    return silver.build(_spark(), max_seq=ctx.get("max_seq"))


def stage_gold(ctx):
    from .lake import gold
    return gold.build(_spark())


def stage_gold_asof(ctx):
    from .lake import gold
    return {T: gold.build(_spark(), as_of=T) for T in (T_VAL, T_TEST)}


def stage_mobility(ctx):
    from .lake import mobility
    return mobility.build(_spark())


def stage_cohorts(ctx):
    from .ml import cohort
    return {T: cohort.build(_spark(), T) for T in (T_VAL, T_TEST)}


def stage_embed(ctx):
    from .ml import embed
    embed.run("minilm")                       # whole in-scope corpus (serving + evaluation)
    for m in ctx.get("models", ["minilm"]):
        if m != "minilm":
            embed.run(m, subset="eval")       # slower encoders: evaluation subset only


def stage_export(ctx):
    from .serving import export
    export.run()


def stage_evaluate(ctx):
    from .ml import evaluate
    r = evaluate.run(T_VAL, T_TEST, tuple(ctx.get("models", ["minilm"])))
    from .serving import analysis
    analysis.run()                            # refresh the /analysis dashboard
    return {"seconds": r["seconds"]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", default=",".join(ORDER[1:]))
    ap.add_argument("--bronze-files", type=int, default=250)
    ap.add_argument("--models", default="minilm")
    a = ap.parse_args(argv)
    stages = [s for s in ORDER if s in a.stages.split(",")]
    ctx = {"bronze_files": a.bronze_files, "models": a.models.split(",")}
    run_id = uuid.uuid4().hex[:8]
    log = Path(config.LAKE_DIR) / "_meta" / "runs.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    for s in stages:
        t = time.time()
        rec = {"run_id": run_id, "stage": s, "started": datetime.datetime.now().isoformat(timespec="seconds")}
        print(f"=== {s}", flush=True)
        try:
            out = globals()[f"stage_{s}"](ctx)
            rec.update(status="ok", seconds=round(time.time() - t, 1), output=out)
        except Exception as e:
            rec.update(status="failed", seconds=round(time.time() - t, 1), error=repr(e))
            traceback.print_exc()
        with open(log, "a") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
        print(f"=== {s}: {rec['status']} in {rec['seconds']}s", flush=True)
        if rec["status"] != "ok":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
