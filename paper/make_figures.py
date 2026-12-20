"""Generate all figures for the final paper from the real pipeline outputs."""
import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "data" / "serving"
OUT = ROOT / "paper" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK, TEAL, ROSE, AMBER, GREY = "#17212b", "#0f766e", "#b4436c", "#b7791f", "#9aa5b1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#888", "axes.titleweight": "bold",
                     "figure.dpi": 200, "savefig.bbox": "tight"})
q = lambda s: duckdb.sql(s).df()
M = S / "mobility"
F = "min_persist = 2 AND quality_filter"


def save(fig, name):
    fig.savefig(OUT / name)
    plt.close(fig)


# Figure 1: architecture -----------------------------------------------------------------
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.set_xlim(0, 10); ax.set_ylim(0, 4.2); ax.axis("off")
def box(x, y, w, h, title, sub, fc="#f7f6f2", ec="#bbb"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=9.5, weight="bold", color=INK)
    ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=7.2, color="#555", linespacing=1.25)
def arrow(x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#777", lw=1.2))
row = 1.75
box(0.05, row, 1.8, 0.95, "OpenAlex S3", "pinned 2026-10-14\n1,898 files, 744 GB")
box(2.15, row, 1.8, 0.95, "Bronze", "streamed, column-pruned\nCS works (216 files)", "#fbf1df", "#e0c48f")
box(4.25, row, 1.8, 0.95, "Silver (Delta)", "clean, dedup, abstracts\nauthorships, citations", "#fbf1df", "#e0c48f")
box(6.35, row, 1.8, 0.95, "Gold (Delta)", "features A/C/E, graph\nmobility, cohorts", "#fbf1df", "#e0c48f")
box(8.25, row, 1.7, 0.95, "Embeddings", "MiniLM / SPECTER\nprofile vectors", "#e3f1ef", "#8cc5bd")
for a, b in [(1.85, 2.15), (3.95, 4.25), (6.05, 6.35), (8.15, 8.25)]:
    arrow(a, row + 0.47, b, row + 0.47)
box(8.25, 0.25, 1.7, 0.95, "FAISS HNSW", "102,831 supervisor\nvectors", "#e3f1ef", "#8cc5bd")
box(6.35, 0.25, 1.8, 0.95, "FastAPI + DuckDB", "ranking & mobility\nendpoints", "#e3f1ef", "#8cc5bd")
box(4.25, 0.25, 1.8, 0.95, "Next.js web app", "8 pages: match, profiles,\nmobility, methodology", "#e3f1ef", "#8cc5bd")
arrow(9.1, row, 9.1, 1.2); arrow(8.25, 0.72, 8.15, 0.72); arrow(6.35, 0.72, 6.05, 0.72)
box(4.25, 3.15, 1.8, 0.9, "Analytics", "Spark SQL, DuckDB\nnotebook, time travel")
box(6.35, 3.15, 1.8, 0.9, "Evaluation", "move prediction\nscaling benchmark")
arrow(7.25, row + 0.95, 7.25, 3.15); arrow(6.8, row + 0.95, 5.5, 3.15)
ax.text(0.05, 0.6, "Orchestration: pipeline DAG +\nPrefect quarterly refresh", fontsize=8, color="#555")
save(fig, "fig1_architecture.png")

# Figure 2: data lineage ------------------------------------------------------------------
st = json.loads((S / "stats.json").read_text())
lin = [("Snapshot works (pinned)", st["snapshot"]["total_records"]),
       ("Works scanned (216 files)", st["bronze"]["rows_scanned"]),
       ("Bronze CS works", st["bronze"]["rows_kept"]),
       ("Silver works", st["tables"]["silver.works"]),
       ("Silver authorship rows", st["tables"]["silver.authorships"]),
       ("Silver citation edges", st["tables"]["silver.citations"]),
       ("Researchers profiled", st["researchers"]),
       ("In-scope works embedded", 720823),
       ("Supervisors in FAISS index", 102831)]
fig, ax = plt.subplots(figsize=(8, 3.6))
names, vals = zip(*lin)
ax.barh(range(len(vals))[::-1], vals, color=[GREY, GREY, AMBER, TEAL, TEAL, TEAL, INK, INK, INK])
ax.set_yticks(range(len(vals))[::-1], names); ax.set_xscale("log")
for i, v in enumerate(vals):
    ax.text(v * 1.15, len(vals) - 1 - i, f"{v:,}", va="center", fontsize=8)
ax.set_xlabel("rows (log scale)"); ax.set_xlim(5e4, 4e9)
save(fig, "fig2_lineage.png")

# Figure 3: benchmark ----------------------------------------------------------------------
r = json.loads((S / "eval" / "results.json").read_text())
rows = [x for x in r["results"] if x["cohort"] == "all" and x["quality_filter"] and x["model"] == "minilm"
        and x["method"] != "pool_upper_bound"]
label = {"gbm": "SupervisorMatch (boosted)", "linear_tuned": "SupervisorMatch (linear, tuned)",
         "linear_default": "SupervisorMatch (linear, default)", "dense_minilm": "Dense MiniLM only",
         "tfidf": "TF-IDF keyword", "citations_subfield": "Citations (same subfield)", "citations_global": "Citations (global)"}
rows.sort(key=lambda x: x["recall@10"])
fig, ax = plt.subplots(figsize=(7.5, 3.4))
y = range(len(rows))
v = [x["recall@10"] * 100 for x in rows]
lo = [max(0, (x["recall@10"] - x["ci"]["recall@10"][0]) * 100) for x in rows]
hi = [(x["ci"]["recall@10"][1] - x["recall@10"]) * 100 for x in rows]
ax.barh(y, v, xerr=[lo, hi], color=[TEAL if x["method"] in ("gbm", "linear_tuned", "linear_default") else GREY for x in rows],
        ecolor=INK, capsize=3)
ax.set_yticks(y, [label[x["method"]] for x in rows])
for i, val in enumerate(v):
    ax.text(val + hi[i] + 0.15, i, f"{val:.1f}%", va="center", fontsize=8)
ax.set_xlabel("Recall@10 (%) with 95% bootstrap CI  ·  n = 1,541 test students, 79,200 candidates")
save(fig, "fig3_benchmark.png")

# Figure 4: scaling --------------------------------------------------------------------------
sc = json.loads((S / "bench" / "scaling.json").read_text())
runs = [x for x in sc["runs"] if x["partitions"] == 64]
fig, ax = plt.subplots(figsize=(6.5, 3.4))
xs = [x["input_rows"] / 1e6 for x in runs]
ax.plot(xs, [x["silver_s"] for x in runs], "o-", color=TEAL, label="silver")
ax.plot(xs, [x["gold_s"] for x in runs], "o-", color=AMBER, label="gold")
ax.plot(xs, [x["total_s"] for x in runs], "o-", color=INK, label="total")
ax.plot([xs[0], xs[-1]], [runs[0]["total_s"], runs[0]["total_s"] * xs[-1] / xs[0]], "--", color=GREY, lw=1, label="linear from 10%")
for x, rr in zip(xs, runs):
    ax.annotate(f'{int(rr["fraction"]*100)}%', (x, rr["total_s"]), textcoords="offset points", xytext=(-8, 6), fontsize=8)
ax.set_xlabel("works scanned (millions)"); ax.set_ylabel("wall time (s)"); ax.set_ylim(0, 1800); ax.legend(frameon=False)
save(fig, "fig4_scaling.png")

# Figure 5: Pakistan flows over time ------------------------------------------------------------
yl = q(f"""select move_year y, sum(case when from_country='PK' then researchers else 0 end) o,
           sum(case when to_country='PK' then researchers else 0 end) i from '{M}/country_flows.parquet'
           where {F} and (from_country='PK' or to_country='PK') and move_year between 2005 and 2025 group by 1 order by 1""")
fig, ax = plt.subplots(figsize=(8, 3.3))
w = 0.4
ax.bar(yl.y - w / 2, yl.o, w, color=ROSE, label="moved out of Pakistan")
ax.bar(yl.y + w / 2, yl.i, w, color=TEAL, label="moved into / returned to Pakistan")
ax.plot(yl.y, yl.i - yl.o, color=INK, lw=1.8, label="net flow")
ax.axhline(0, color="#999", lw=0.8)
ax.set_xticks(range(2005, 2026, 2)); ax.set_ylabel("researchers"); ax.legend(frameon=False, fontsize=8, loc="upper left")
save(fig, "fig5_pk_flows.png")

# Figure 6: destinations and origin universities --------------------------------------------------
dest = q(f"select to_country c, sum(researchers) n from '{M}/country_flows.parquet' where {F} and from_country='PK' group by 1 order by 2 desc limit 10")
org = q(f"""select from_inst_name c, sum(researchers) n from '{M}/pk_institution_flows.parquet' where {F}
            and from_country='PK' and to_country<>'PK' and from_inst_name is not null group by 1 order by 2 desc limit 8""")
names_c = {"CN": "China", "SA": "Saudi Arabia", "GB": "United Kingdom", "MY": "Malaysia", "KR": "South Korea",
           "US": "United States", "AU": "Australia", "AE": "UAE", "IE": "Ireland", "CA": "Canada", "DE": "Germany", "IT": "Italy"}
short = {"COMSATS University Islamabad": "COMSATS", "National University of Sciences and Technology": "NUST",
         "National University of Computer and Emerging Sciences": "FAST-NUCES",
         "International Islamic University, Islamabad": "IIU Islamabad", "Lahore University of Management Sciences": "LUMS",
         "Information Technology University": "ITU Lahore", "Bahria University": "Bahria", "University of Management and Technology": "UMT"}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5, 3.4))
a1.barh(range(len(dest))[::-1], dest.n, color=ROSE); a1.set_yticks(range(len(dest))[::-1], [names_c.get(c, c) for c in dest.c])
a1.set_title("Destination countries", fontsize=10); a1.set_xlabel("researchers")
a2.barh(range(len(org))[::-1], org.n, color=INK); a2.set_yticks(range(len(org))[::-1], [short.get(c, c) for c in org.c])
a2.set_title("Pakistani origin universities", fontsize=10); a2.set_xlabel("researchers")
fig.tight_layout()
save(fig, "fig6_destinations.png")

# Figure 7: career stage at move --------------------------------------------------------------------
cs = q(f"""select career_age a, sum(researchers) n from '{M}/pk_career_stage.parquet' where {F} and from_country='PK'
           and to_country<>'PK' and career_age between 0 and 20 group by 1 order by 1""")
fig, ax = plt.subplots(figsize=(6.5, 2.9))
ax.bar(cs.a, cs.n, color=AMBER); ax.set_xlabel("years since first publication at time of move"); ax.set_ylabel("researchers")
ax.set_xticks(range(0, 21, 2))
save(fig, "fig7_career_stage.png")
print("figures written to", OUT)
