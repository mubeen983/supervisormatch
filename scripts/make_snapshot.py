"""Bake precomputed API responses into web/public/snapshot/ so the deployed site works
even when the live search backend is offline. Requires the API running on :8000.

  .venv/bin/python scripts/make_snapshot.py
"""
import json
import re
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8000/api"
OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "snapshot"


def key(path):  # must match snapshotKey() in web/lib/api.ts
    return re.sub(r"_+$", "", re.sub(r"[^A-Za-z0-9]+", "_", path.lstrip("/")))


def get(path):
    with urllib.request.urlopen(API + path, timeout=120) as r:
        return json.load(r)


def save(path):
    try:
        data = get(path)
    except Exception as e:
        print("skip", path, e)
        return None
    (OUT / f"{key(path)}.json").write_text(json.dumps(data, separators=(",", ":")))
    return data


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*.json"):
        f.unlink()
    for p in ["/stats", "/presets", "/meta/countries", "/eval", "/eval/encoders", "/pipeline",
              "/topics/trends?scope=global", "/topics/trends?scope=pk", "/mobility/movers?limit=60"]:
        save(p)
    a = save("/analysis")

    # mobility: every filter combination for Pakistan, default view for the 25 busiest countries
    for persist in (1, 2, 3):
        for quality in ("true", "false"):
            for since in (2000, 2005, 2010, 2015, 2020):
                save(f"/mobility/summary?country=PK&persist={persist}&quality={quality}&since={since}")
    busiest = {"PK"}
    for r in a["net_countries"]:
        busiest.add(r["country"])
    for c in a["researcher_countries"]:
        busiest.add(c["country"])
    for c in sorted(busiest)[:40]:
        save(f"/mobility/sensitivity?country={c}")
        if c != "PK":
            save(f"/mobility/summary?country={c}&persist=2&quality=true&since=2005")

    # profiles linked from the dashboards
    people = {r["author_id"] for r in a["top_collaborators"]}
    people |= {m["author_id"] for m in get("/mobility/movers?limit=60")[:30]}
    for q in ["Low-resource NLP and machine translation for Urdu", "medical image segmentation deep learning",
              "federated learning privacy", "intrusion detection IoT deep learning", "reinforcement learning robotics"]:
        try:
            req = urllib.request.Request(API + "/match", data=json.dumps({"text": q, "k": 10, "exclude_countries": ["PK"]}).encode(),
                                         headers={"content-type": "application/json"})
            people |= {r["author_id"] for r in json.load(urllib.request.urlopen(req, timeout=120))["results"]}
        except Exception as e:
            print("match skip", e)
    insts = {r["inst_id"] for r in a["institutions"] + a["pk_institutions"]}
    for pid in sorted(people):
        r = save(f"/researcher/{pid}")
        save(f"/researcher/{pid}/network")
        if r and r.get("cur_inst_id"):
            insts.add(r["cur_inst_id"])
    for iid in sorted(insts):
        save(f"/institution/{iid}")
    files = list(OUT.glob("*.json"))
    print(f"snapshot: {len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB -> {OUT}")


if __name__ == "__main__":
    main()
