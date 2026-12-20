"""Precompute the full results analysis shown on the /analysis dashboard.

Reads the serving snapshot (Parquet, via DuckDB), the evaluation and scaling results and the
pipeline run log, and writes SERVING_DIR/analysis.json. Run after export/evaluation:

  PYTHONPATH=src .venv/bin/python -m supervisormatch.serving.analysis
"""
import json
from pathlib import Path

import duckdb

from .. import config

S = Path(config.SERVING_DIR)
LAKE = Path(config.LAKE_DIR)


def run():
    con = duckdb.connect()
    for t in ["researchers", "works", "coauthor_edges", "institution_year", "topic_trends", "moves", "work_authors"]:
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{S / f'{t}.parquet'}')")
    for t in ["country_flows", "pk_institution_flows", "pk_career_stage", "pk_subfields", "pk_status"]:
        con.execute(f"CREATE VIEW m_{t} AS SELECT * FROM read_parquet('{S / 'mobility' / f'{t}.parquet'}')")
    q = lambda sql: json.loads(con.execute(sql).df().to_json(orient="records"))
    one = lambda sql: con.execute(sql).fetchone()
    F = "min_persist = 2 AND quality_filter"
    out = {}

    # ---------------------------------------------------------------- 1. corpus
    stats = json.loads((S / "stats.json").read_text())
    n_works, n_scope, n_abs_cit = one("SELECT count(*), sum(in_scope::int), avg(cited_by_count) FROM works")
    out["corpus"] = {
        "snapshot": stats.get("snapshot"), "bronze": stats.get("bronze"), "tables": stats.get("tables"),
        "works": n_works, "in_scope": int(n_scope), "mean_citations": n_abs_cit,
        "researchers": stats["researchers"], "candidates": stats["candidates"],
        "edges": one("SELECT count(*) FROM coauthor_edges")[0],
        "institutions": one("SELECT count(DISTINCT inst_id) FROM institution_year")[0],
        "countries": one("SELECT count(DISTINCT country) FROM institution_year")[0],
    }
    out["works_by_year"] = q("""SELECT year, count(*) works, sum(in_scope::int) in_scope FROM works
                                WHERE year BETWEEN 2000 AND 2025 GROUP BY 1 ORDER BY 1""")
    out["subfields"] = q("""SELECT subfield_name name, count(*) works FROM works WHERE subfield_name IS NOT NULL
                            GROUP BY 1 ORDER BY 2 DESC LIMIT 12""")
    out["topics"] = q("""SELECT topic_name name, count(*) works FROM works WHERE topic_name IS NOT NULL
                         GROUP BY 1 ORDER BY 2 DESC LIMIT 15""")
    out["team_size"] = q("""SELECT CASE WHEN n_authors >= 10 THEN '10+' ELSE n_authors::varchar END bucket,
                                   min(n_authors) o, count(*) works FROM works WHERE n_authors >= 1
                            GROUP BY 1 ORDER BY o""")
    out["team_size_trend"] = q("""SELECT year, round(avg(n_authors), 2) mean_authors FROM works
                                  WHERE year BETWEEN 2000 AND 2025 AND n_authors BETWEEN 1 AND 100 GROUP BY 1 ORDER BY 1""")
    out["citations_dist"] = q("""SELECT b bucket, o, count(*) works FROM (SELECT
           CASE WHEN cited_by_count = 0 THEN '0' WHEN cited_by_count <= 5 THEN '1–5' WHEN cited_by_count <= 20 THEN '6–20'
                WHEN cited_by_count <= 100 THEN '21–100' WHEN cited_by_count <= 1000 THEN '101–1,000' ELSE '1,000+' END b,
           CASE WHEN cited_by_count = 0 THEN 0 WHEN cited_by_count <= 5 THEN 1 WHEN cited_by_count <= 20 THEN 2
                WHEN cited_by_count <= 100 THEN 3 WHEN cited_by_count <= 1000 THEN 4 ELSE 5 END o FROM works) GROUP BY 1, 2 ORDER BY 2""")
    top_cited = one("""SELECT sum(c) / (SELECT sum(cited_by_count) FROM works) FROM
                       (SELECT cited_by_count c FROM works ORDER BY 1 DESC LIMIT (SELECT count(*) // 100 FROM works))""")[0]
    out["citation_concentration_top1pct"] = top_cited

    # ---------------------------------------------------------------- 2. researchers
    out["researcher_countries"] = q("""SELECT cur_country country, count(*) researchers, sum(is_candidate::int) supervisors
                                       FROM researchers WHERE cur_country IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 15""")
    out["institutions"] = q("""SELECT inst_id, any_value(inst_name) name, any_value(country) country, sum(researchers) researchers
                               FROM institution_year WHERE year = 2025 GROUP BY 1 ORDER BY 4 DESC LIMIT 15""")
    out["pk_institutions"] = q("""SELECT inst_id, any_value(inst_name) name, sum(researchers) researchers FROM institution_year
                                  WHERE year = 2025 AND country = 'PK' GROUP BY 1 ORDER BY 3 DESC LIMIT 12""")
    out["activity_dist"] = q("""SELECT b bucket, o, count(*) researchers FROM (SELECT
           CASE WHEN n_recent = 0 THEN '0' WHEN n_recent = 1 THEN '1' WHEN n_recent <= 3 THEN '2–3' WHEN n_recent <= 10 THEN '4–10'
                WHEN n_recent <= 30 THEN '11–30' ELSE '31+' END b,
           CASE WHEN n_recent = 0 THEN 0 WHEN n_recent = 1 THEN 1 WHEN n_recent <= 3 THEN 2 WHEN n_recent <= 10 THEN 3
                WHEN n_recent <= 30 THEN 4 ELSE 5 END o FROM researchers) GROUP BY 1, 2 ORDER BY 2""")
    out["hindex_dist"] = q("""SELECT b bucket, o, count(*) supervisors FROM (SELECT
           CASE WHEN h_index <= 1 THEN '0–1' WHEN h_index <= 3 THEN '2–3' WHEN h_index <= 5 THEN '4–5'
                WHEN h_index <= 10 THEN '6–10' WHEN h_index <= 20 THEN '11–20' ELSE '21+' END b,
           CASE WHEN h_index <= 1 THEN 0 WHEN h_index <= 3 THEN 1 WHEN h_index <= 5 THEN 2 WHEN h_index <= 10 THEN 3
                WHEN h_index <= 20 THEN 4 ELSE 5 END o FROM researchers WHERE is_candidate) GROUP BY 1, 2 ORDER BY 2""")
    out["mentorship_dist"] = q("""SELECT floor(least(early_career_share, 0.999) * 10) / 10 bin, count(*) supervisors
                                  FROM researchers WHERE is_candidate AND early_career_share IS NOT NULL GROUP BY 1 ORDER BY 1""")
    cs = one("""SELECT avg(early_career_share), avg((n_mentees_recent > 0)::int), avg((collab_pk_people > 0)::int),
                       median(n_recent), median(h_index), avg(topic_shift) FROM researchers WHERE is_candidate""")
    out["supervisor_summary"] = {"mean_early_share": cs[0], "share_with_mentees": cs[1], "share_with_pk_ties": cs[2],
                                 "median_recent": cs[3], "median_h": cs[4], "mean_topic_shift": cs[5]}
    out["pk_ties_by_country"] = q("""SELECT cur_country country, sum(collab_pk_people) pk_coauthors,
                                     sum((collab_pk_people > 0)::int) supervisors_with_ties
                                     FROM researchers WHERE is_candidate AND cur_country IS NOT NULL AND cur_country <> 'PK'
                                     GROUP BY 1 ORDER BY 3 DESC LIMIT 12""")
    out["quality"] = q("""SELECT coalesce(flag_reason, 'not flagged') reason, count(*) n FROM researchers GROUP BY 1 ORDER BY 2 DESC""")

    # ---------------------------------------------------------------- 3. network
    deg = one("""WITH d AS (SELECT a id, count(*) k FROM coauthor_edges GROUP BY 1 UNION ALL SELECT b, count(*) FROM coauthor_edges GROUP BY 1),
                 dd AS (SELECT id, sum(k) k FROM d GROUP BY 1) SELECT count(*), avg(k), median(k), max(k) FROM dd""")
    out["network"] = {"nodes": deg[0], "mean_degree": deg[1], "median_degree": deg[2], "max_degree": deg[3],
                      "edges": out["corpus"]["edges"],
                      "repeat_share": one("SELECT avg((weight > 1)::int) FROM coauthor_edges")[0]}
    out["degree_dist"] = q("""WITH d AS (SELECT a id FROM coauthor_edges UNION ALL SELECT b FROM coauthor_edges),
                              dd AS (SELECT id, count(*) k FROM d GROUP BY 1)
                              SELECT CASE WHEN k = 1 THEN '1' WHEN k <= 3 THEN '2–3' WHEN k <= 10 THEN '4–10' WHEN k <= 30 THEN '11–30'
                                          WHEN k <= 100 THEN '31–100' ELSE '100+' END bucket, min(k) o, count(*) researchers
                              FROM dd GROUP BY 1 ORDER BY o""")
    out["top_collaborators"] = q("""WITH d AS (SELECT a id FROM coauthor_edges UNION ALL SELECT b FROM coauthor_edges),
                                    dd AS (SELECT id, count(*) k FROM d GROUP BY 1)
                                    SELECT dd.id author_id, r.author_name name, r.cur_inst_name institution, r.cur_country country, dd.k coauthors
                                    FROM dd JOIN researchers r ON r.author_id = dd.id WHERE NOT coalesce(r.flagged, false)
                                    ORDER BY dd.k DESC LIMIT 10""")

    # ---------------------------------------------------------------- 4. evaluation
    ev = json.loads((S / "eval" / "results.json").read_text())
    out["evaluation"] = {"T_val": ev["T_val"], "T_test": ev["T_test"], "pool": ev["pool"], "cohorts": ev["cohorts"],
                         "results": ev["results"]}

    # ---------------------------------------------------------------- 5. mobility
    out["mobility_totals"] = q("""SELECT min_persist, quality_filter, sum(researchers) moves FROM m_country_flows GROUP BY 1, 2 ORDER BY 1, 2""")
    out["corridors"] = q(f"""SELECT from_country src, to_country dst, sum(researchers) n FROM m_country_flows WHERE {F}
                              GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 15""")
    out["net_countries"] = q(f"""WITH o AS (SELECT from_country c, sum(researchers) n FROM m_country_flows WHERE {F} GROUP BY 1),
                                  i AS (SELECT to_country c, sum(researchers) n FROM m_country_flows WHERE {F} GROUP BY 1)
                                  SELECT coalesce(i.c, o.c) country, coalesce(i.n, 0) inflow, coalesce(o.n, 0) outflow,
                                         coalesce(i.n, 0) - coalesce(o.n, 0) net
                                  FROM i FULL JOIN o ON i.c = o.c WHERE coalesce(i.n, 0) + coalesce(o.n, 0) >= 300 ORDER BY net DESC""")
    out["pk_yearly"] = q(f"""SELECT move_year AS "year", sum(CASE WHEN from_country = 'PK' THEN researchers ELSE 0 END) outflow,
                              sum(CASE WHEN to_country = 'PK' THEN researchers ELSE 0 END) inflow FROM m_country_flows
                              WHERE {F} AND (from_country = 'PK' OR to_country = 'PK') AND move_year BETWEEN 2005 AND 2025
                              GROUP BY 1 ORDER BY 1""")
    out["pk_destinations"] = q(f"""SELECT to_country country, sum(researchers) n FROM m_country_flows WHERE {F} AND from_country = 'PK'
                                    GROUP BY 1 ORDER BY 2 DESC LIMIT 12""")
    out["pk_sources"] = q(f"""SELECT from_country country, sum(researchers) n FROM m_country_flows WHERE {F} AND to_country = 'PK'
                               GROUP BY 1 ORDER BY 2 DESC LIMIT 10""")
    out["pk_origin_unis"] = q(f"""SELECT from_inst_name name, sum(researchers) n FROM m_pk_institution_flows WHERE {F}
                                   AND from_country = 'PK' AND to_country <> 'PK' AND from_inst_name IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 10""")
    out["pk_career"] = q(f"""SELECT career_age, sum(researchers) n FROM m_pk_career_stage WHERE {F} AND from_country = 'PK'
                              AND to_country <> 'PK' AND career_age BETWEEN 0 AND 20 GROUP BY 1 ORDER BY 1""")
    out["pk_subfields"] = q(f"""SELECT main_subfield name, sum(researchers) n FROM m_pk_subfields WHERE {F} AND from_country = 'PK'
                                 AND to_country <> 'PK' AND main_subfield IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 8""")
    out["pk_status"] = q("SELECT status, sum(researchers) n FROM m_pk_status WHERE NOT flagged GROUP BY 1 ORDER BY 2 DESC")
    out["pk_sensitivity"] = q("""SELECT min_persist, quality_filter, sum(researchers) n FROM m_country_flows WHERE from_country = 'PK'
                                 GROUP BY 1, 2 ORDER BY 1, 2""")

    # ---------------------------------------------------------------- 6. topics
    def trends(col):
        return q(f"""WITH t AS (SELECT topic_name, any_value(subfield_name) subfield,
                         sum(CASE WHEN year BETWEEN 2023 AND 2025 THEN {col} ELSE 0 END) recent,
                         sum(CASE WHEN year BETWEEN 2020 AND 2022 THEN {col} ELSE 0 END) prior,
                         max(CASE WHEN year BETWEEN 2023 AND 2025 THEN {col} ELSE 0 END) peak,
                         max(CASE WHEN year BETWEEN 2015 AND 2022 THEN {col} ELSE 0 END) peak_before FROM
                         (SELECT topic_name, subfield_name, year, sum({col}) {col} FROM topic_trends GROUP BY 1, 2, 3) GROUP BY 1)
                     SELECT topic_name, subfield, recent, prior, (recent + 1.0) / (prior + 1.0) growth FROM t
                     WHERE recent >= 10 AND prior >= 5 AND peak <= 0.6 * recent AND peak <= 8 * greatest(peak_before, 1)
                     ORDER BY growth DESC LIMIT 10""")
    out["rising_global"], out["rising_pk"] = trends("works"), trends("pk_works")
    out["pk_share_by_year"] = q("""SELECT year, sum(pk_works) pk, sum(works) total, sum(pk_works) * 100.0 / sum(works) share
                                   FROM topic_trends WHERE year BETWEEN 2005 AND 2025 GROUP BY 1 ORDER BY 1""")

    # ---------------------------------------------------------------- 7. scaling and pipeline
    b = S / "bench" / "scaling.json"
    out["scaling"] = json.loads(b.read_text()) if b.exists() else None
    runs = [json.loads(l) for l in (LAKE / "_meta" / "runs.jsonl").read_text().splitlines()]
    last = {}
    for r in runs:
        if r["status"] == "ok":
            last[r["stage"]] = r["seconds"]
    out["pipeline_seconds"] = [{"stage": k, "seconds": v} for k, v in last.items()]

    (S / "analysis.json").write_text(json.dumps(out, indent=1, default=str))
    print(f"[analysis] wrote {S / 'analysis.json'}", flush=True)
    return out


if __name__ == "__main__":
    run()
