"use client";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, FEATURE_LABELS, fmt } from "@/lib/api";
import { Section, Spinner, Tabs } from "@/components/ui";

const NAMES: Record<string, string> = {
  pool_upper_bound: "Retrieval pool (upper bound)", citations_global: "Citation count (global)",
  citations_subfield: "Citation count (same subfield)", tfidf: "TF-IDF keyword match", dense_minilm: "Dense MiniLM only",
  dense_specter: "Dense SPECTER only", linear_default: "SupervisorMatch linear (default)", linear_tuned: "SupervisorMatch linear (tuned)",
  gbm: "SupervisorMatch gradient-boosted",
};

const label = (r: any) => (NAMES[r.method] || r.method) + (r.model !== "minilm" && !r.method.startsWith("dense") && !["tfidf", "citations_global", "citations_subfield"].includes(r.method) ? ` · ${r.model.toUpperCase()}` : "");

export default function Methodology() {
  const [p, setP] = useState<any>(null);
  const [ev, setEv] = useState<any>(null);
  const [cohort, setCohort] = useState("all");
  const [qf, setQf] = useState("true");
  const [enc, setEnc] = useState<any>(null);
  useEffect(() => { api("/pipeline").then(setP); api("/eval").then(setEv).catch(() => setEv({ results: [] })); api("/eval/encoders").then(setEnc).catch(() => {}); }, []);
  if (!p) return <Spinner />;
  const b = p.bronze || {};
  const funnel = [
    ["OpenAlex snapshot (pinned)", p.snapshot?.total_records, `${p.snapshot?.total_files} Parquet files, ${fmt(p.snapshot?.total_bytes / 1e9)} GB`],
    ["Works scanned (random file sample)", b.rows_scanned, `${b.files} files · ${fmt(b.bytes_read / 1e9, 1)} GB fetched of ${fmt(b.file_bytes / 1e9, 1)} GB (column pruning)`],
    ["Bronze: computer science works", b.rows_kept, "primary topic field = Computer Science"],
    ["Silver: cleaned, deduplicated works", p.tables?.["silver.works"], "+ API histories of Pakistan-linked authors, retracted / paratext removed"],
    ["Silver: authorship rows", p.tables?.["silver.authorships"], "work × author × institution"],
    ["Silver: citation edges", p.tables?.["silver.citations"], "work → referenced work"],
    ["Gold: researcher profiles", p.researchers, "features as of the latest year"],
    ["Gold: rankable supervisors", p.candidates, "≥2 papers in 5 years and ≥1 senior-author paper"],
  ];
  const max = Math.max(...funnel.map((f) => Number(f[1]) || 0));
  const rows = (ev?.results || []).filter((r: any) => r.cohort === cohort && String(r.quality_filter) === qf)
    .sort((a: any, b: any) => b.mrr - a.mrr);
  const chart = rows.filter((r: any) => r.method !== "pool_upper_bound" || r.model === "minilm").filter((r: any) => r.method !== "pool_upper_bound").map((r: any) => ({
    name: label(r), recall: +(r["recall@10"] * 100).toFixed(1),
    err: r.ci?.["recall@10"] ? [(r["recall@10"] - r.ci["recall@10"][0]) * 100, (r.ci["recall@10"][1] - r["recall@10"]) * 100] : [0, 0],
  }));
  const sc = p.scaling;
  return (
    <div className="fade-in space-y-6">
      <header>
        <div className="label">Methodology</div>
        <h1 className="h-display mt-1 text-4xl font-semibold">How SupervisorMatch is built and evaluated</h1>
        <p className="mt-1 max-w-3xl text-muted">A Spark + Delta Lake lakehouse over the OpenAlex scholarly graph (bronze → silver → gold), dense
          embeddings with a FAISS index, a feature-based re-ranker evaluated on historical supervisor moves, and a mobility analysis of
          Pakistan-affiliated researchers.</p>
      </header>

      <Section title="Architecture">
        <div className="grid items-stretch gap-2 text-sm md:grid-cols-[1fr_auto_1fr_auto_1fr_auto_1fr_auto_1fr]">
          {[
            ["OpenAlex S3", "Parquet snapshot, 1,898 files, pinned release + manifest"],
            ["Bronze", "Streaming extractor: nested-column pruning, CS predicate, seeded random file order, resumable"],
            ["Silver (Delta)", "Spark: abstract rebuild, dedup on ids, scope flags, authorships, citations, quality signals"],
            ["Gold (Delta)", "Spark: features A/C/E as-of cutoffs, co-author graph, mobility runs and moves, cohorts"],
            ["Serving", "MiniLM embeddings → FAISS HNSW, DuckDB over Parquet, FastAPI → Next.js"],
          ].map(([t, d], i, a) => (
            <div key={t} className="contents">
              <div className={`rounded-xl border p-3 ${i === 0 ? "border-line bg-paper" : i === 4 ? "border-accent/40 bg-accent-soft" : "border-amber/30 bg-amber-soft"}`}>
                <div className="font-semibold">{t}</div><div className="mt-1 text-xs text-muted">{d}</div>
              </div>
              {i < a.length - 1 && <div className="hidden self-center text-muted md:block">→</div>}
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-muted">Orchestration: <code>python -m supervisormatch.pipeline</code> runs the dependency-ordered DAG and logs every stage;
          <code> flows/quarterly_refresh.py</code> schedules it with Prefect. Delta tables give versioning and time travel for every refresh.</p>
      </Section>

      <Section title="Data lineage" sub="Row counts at each layer of this build">
        <div className="space-y-2">{funnel.map(([l, n, d]) => (
          <div key={l as string} className="grid items-center gap-3 md:grid-cols-[260px_1fr_120px]">
            <div className="text-sm font-medium">{l}</div>
            <div><div className="h-5 rounded bg-accent/80" style={{ width: `${Math.max(0.6, Math.log10(Number(n) || 1) / Math.log10(max) * 100)}%` }} />
              <div className="mt-0.5 text-[11px] text-muted">{d}</div></div>
            <div className="text-right font-mono text-sm">{fmt(Number(n))}</div>
          </div>))}</div>
        <p className="mt-2 text-[11px] text-muted">Bar length is log-scaled.</p>
      </Section>

      <Section title="Move-prediction benchmark (RO3)"
        sub={ev?.T_test ? `Given only a student's papers before ${ev.T_test}, can the system retrieve the new senior co-author they publish with at a new institution in ${ev.T_test}–${ev.T_test + 2}? Weights and the boosted model were fitted on the ${ev.T_val} cutoff.` : "Run the evaluation to populate this section."}
        right={<div className="flex gap-2"><Tabs value={cohort} onChange={setCohort} tabs={[["all", "All students"], ["pakistan", "Pakistan-linked"]]} />
          <Tabs value={qf} onChange={setQf} tabs={[["true", "Quality-filtered"], ["false", "Unfiltered"]]} /></div>}>
        {rows.length > 0 && (
          <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={chart} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid horizontal={false} stroke="#eee" /><XAxis type="number" unit="%" fontSize={11} /><YAxis type="category" dataKey="name" width={190} fontSize={10.5} />
                <Tooltip /><Bar dataKey="recall" name="Recall@10 (%)" fill="#0f766e" radius={[0, 3, 3, 0]}><ErrorBar dataKey="err" width={4} stroke="#17212b" /></Bar>
              </BarChart>
            </ResponsiveContainer>
            <div className="overflow-x-auto"><table className="w-full text-sm">
              <thead className="text-left text-xs text-muted"><tr><th className="py-1">Method</th><th className="text-right">n</th><th className="text-right">R@10</th><th className="text-right">R@50</th><th className="text-right">MRR</th><th className="text-right">nDCG@10</th></tr></thead>
              <tbody>{rows.map((r: any) => (
                <tr key={r.method + r.model} className={`border-t border-line ${r.method.startsWith("linear") || r.method === "gbm" ? "font-semibold" : ""}`}>
                  <td className="py-1.5">{label(r)}</td><td className="text-right text-muted">{r.n}</td>
                  <td className="text-right">{fmt(r["recall@10"] * 100, 1)}%{r.ci?.["recall@10"] && <div className="text-[10px] font-normal text-muted">[{fmt(r.ci["recall@10"][0] * 100, 1)}–{fmt(r.ci["recall@10"][1] * 100, 1)}]</div>}</td>
                  <td className="text-right">{fmt(r["recall@50"] * 100, 1)}%</td><td className="text-right">{fmt(r.mrr, 3)}</td><td className="text-right">{fmt(r["ndcg@10"], 3)}</td>
                </tr>))}</tbody>
            </table>
              <p className="mt-2 text-[11px] text-muted">Brackets: 95% bootstrap confidence intervals. &ldquo;Retrieval pool&rdquo; is the share of students whose true supervisor is among the 1,000 candidates the re-ranker sees.</p>
            </div>
          </div>
        )}
        {ev?.cohorts?.tuned_weights && (
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <div className="rounded-xl bg-paper p-4 text-sm"><div className="label mb-2">Weights tuned on the validation cutoff</div>
              {Object.entries(ev.cohorts.tuned_weights).map(([k, v]: any) => <div key={k} className="flex justify-between"><span>{FEATURE_LABELS[k]?.name || k}</span><span className="font-mono">{v.toFixed(2)}</span></div>)}</div>
            <div className="rounded-xl bg-paper p-4 text-sm"><div className="label mb-2">Boosted-model permutation importance</div>
              {Object.entries(ev.cohorts.gbm_feature_importance || {}).sort((a: any, b: any) => b[1] - a[1]).map(([k, v]: any) => <div key={k} className="flex justify-between"><span>{FEATURE_LABELS[k]?.name || k}</span><span className="font-mono">{v.toFixed(4)}</span></div>)}</div>
          </div>
        )}
      </Section>

      {enc && (
        <Section title="Encoder comparison: SPECTER vs. MiniLM" sub={enc.note}>
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted"><tr><th className="py-1">Method</th><th>Encoder</th><th className="text-right">n</th><th className="text-right">Pool recall</th><th className="text-right">R@10</th><th className="text-right">MRR</th></tr></thead>
            <tbody>{["pool_upper_bound", "dense_minilm", "dense_specter", "linear_tuned", "gbm"].flatMap((m) =>
              enc.results.filter((r: any) => r.cohort === "all" && r.quality_filter && r.method === m)).map((r: any) => (
              <tr key={r.method + r.model} className="border-t border-line"><td className="py-1.5">{NAMES[r.method] || r.method}</td><td>{r.model}</td>
                <td className="text-right text-muted">{r.n}</td><td className="text-right">{r.method === "pool_upper_bound" ? fmt(r["recall@10"] * 100, 1) + "%" : ""}</td>
                <td className="text-right">{r.method !== "pool_upper_bound" ? fmt(r["recall@10"] * 100, 1) + "%" : ""}</td><td className="text-right">{r.method !== "pool_upper_bound" ? fmt(r.mrr, 3) : ""}</td></tr>))}</tbody>
          </table>
          <p className="mt-2 text-xs text-muted">SPECTER (citation-informed, 768-d) and MiniLM (384-d) bring the same share of true supervisors into the candidate pool (31.7% vs 31.4%), but MiniLM ranks them better both alone and after re-ranking, and is ~7× faster on this laptop, so it serves the live index.</p>
        </Section>
      )}

      <Section title="Scalability benchmark" sub="Silver + gold Spark jobs on 10/25/50/100% prefixes of the bronze file order (each prefix is a random sample)">
        {sc ? (
          <div className="grid gap-6 lg:grid-cols-2">
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={sc.runs.filter((r: any) => r.partitions === sc.default_partitions)}>
                <CartesianGrid stroke="#eee" /><XAxis dataKey="input_rows" fontSize={11} tickFormatter={(v) => `${(v / 1e6).toFixed(1)}M`} /><YAxis fontSize={11} unit="s" /><Tooltip /><Legend />
                <Line dataKey="silver_s" name="silver (s)" stroke="#0f766e" strokeWidth={2} />
                <Line dataKey="gold_s" name="gold (s)" stroke="#b7791f" strokeWidth={2} />
                <Line dataKey="total_s" name="total (s)" stroke="#17212b" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
            <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th>Sample</th><th>Partitions</th><th className="text-right">Works scanned</th><th className="text-right">Silver s</th><th className="text-right">Gold s</th><th className="text-right">Shuffle MB</th></tr></thead>
              <tbody>{sc.runs.map((r: any, i: number) => (
                <tr key={i} className="border-t border-line"><td className="py-1">{r.fraction * 100}%</td><td>{r.partitions}</td><td className="text-right">{fmt(r.input_rows)}</td>
                  <td className="text-right">{fmt(r.silver_s, 1)}</td><td className="text-right">{fmt(r.gold_s, 1)}</td><td className="text-right">{fmt(r.shuffle_mb)}</td></tr>))}</tbody></table>
          </div>
        ) : <p className="text-sm text-muted">Run <code>python -m supervisormatch.bench.scaling</code> to populate this section.</p>}
      </Section>

      <Section title="Limitations">
        <ul className="list-disc space-y-1.5 pl-5 text-sm">
          <li><b>Sample, not census.</b> This laptop build streamed a pinned random sample of snapshot files at ~3 MB/s; the same code runs unchanged on all 1,898 files on a cluster (see <code>notebooks/full_snapshot_databricks.py</code>).</li>
          <li><b>Author disambiguation.</b> OpenAlex clusters author profiles algorithmically. Over-merged profiles are flagged (implausible productivity, too many countries in one year), and every mobility number is shown with and without that filter.</li>
          <li><b>Incomplete affiliations.</b> Authorships without an institution cannot place a researcher, so mobility counts are lower bounds.</li>
          <li><b>Fit is not an opening.</b> Nothing in bibliographic data shows funding or whether someone takes students.</li>
          <li><b>Proxies.</b> Last-author position as &ldquo;senior author&rdquo; and early first authors as &ldquo;mentees&rdquo; are computer-science conventions, not ground truth.</li>
        </ul>
      </Section>
    </div>
  );
}
