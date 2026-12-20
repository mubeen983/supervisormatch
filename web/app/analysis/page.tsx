"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, ErrorBar, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, fmt } from "@/lib/api";
import { countryName, flag } from "@/lib/countries";
import { Section, Spinner, Stat } from "@/components/ui";

const TEAL = "#0f766e", AMBER = "#b7791f", ROSE = "#b4436c", INK = "#17212b", GREY = "#9aa5b1", BLUE = "#3b82a6";
const SECTIONS = [
  ["findings", "Key findings"], ["data", "1 · Data"], ["researchers", "2 · Researchers"], ["network", "3 · Network"],
  ["ranking", "4 · Ranking evaluation"], ["mobility", "5 · Mobility"], ["topics", "6 · Topics"], ["scaling", "7 · Scaling"],
];
const METHOD: Record<string, string> = {
  pool_upper_bound: "Retrieval pool (ceiling)", gbm: "SupervisorMatch boosted", linear_tuned: "SupervisorMatch linear (tuned)",
  linear_default: "SupervisorMatch linear (default)", dense_minilm: "Dense MiniLM only", dense_specter: "Dense SPECTER only",
  tfidf: "TF-IDF keyword", citations_subfield: "Citations (subfield)", citations_global: "Citations (global)",
};
const FEAT: Record<string, string> = { fit: "Topic fit", A: "Activity", C: "Regional ties", E: "Mentorship", impact: "Impact",
  recency: "Recency", cites: "You cite them", network: "Network" };
const pct = (x: number, d = 1) => `${fmt(x * 100, d)}%`;

function Insight({ children }: { children: React.ReactNode }) {
  return <div className="mt-4 rounded-xl border border-accent/25 bg-accent-soft px-4 py-3 text-sm"><b className="text-accent">Insight · </b>{children}</div>;
}
function H({ id, n, title, sub }: { id: string; n: string; title: string; sub: string }) {
  return (
    <div id={id} className="scroll-mt-28 pt-6">
      <div className="label">{n}</div>
      <h2 className="h-display text-3xl font-semibold">{title}</h2>
      <p className="mt-1 max-w-3xl text-sm text-muted">{sub}</p>
    </div>
  );
}
function HBar({ data, k, label, color, height = 300, width = 170, fmtLabel }: any) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ left: 4, right: 16 }}>
        <CartesianGrid horizontal={false} stroke="#eee" />
        <XAxis type="number" fontSize={11} tickFormatter={(v) => fmt(v)} />
        <YAxis type="category" dataKey={label} width={width} fontSize={10.5} tickFormatter={fmtLabel} interval={0} />
        <Tooltip formatter={(v: any) => fmt(v)} /><Bar dataKey={k} fill={color} radius={[0, 3, 3, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function Analysis() {
  const [a, setA] = useState<any>(null);
  const [cohort, setCohort] = useState("all");
  useEffect(() => { api("/analysis").then(setA); }, []);
  if (!a) return <Spinner label="Loading the analysis" />;

  const c = a.corpus, b = c.bronze, sup = a.supervisor_summary, net = a.network;
  const ev = a.evaluation.results.filter((r: any) => r.quality_filter && r.cohort === cohort);
  const evM = ev.filter((r: any) => r.model === "minilm");
  const get = (rows: any[], m: string, model = "minilm") => rows.find((r) => r.method === m && r.model === model);
  const gbm = get(evM, "gbm"), tfidf = get(evM, "tfidf"), cit = get(evM, "citations_global"), pool = get(evM, "pool_upper_bound");
  const evChart = evM.filter((r: any) => r.method !== "pool_upper_bound").sort((x: any, y: any) => y["recall@10"] - x["recall@10"]).map((r: any) => ({
    name: METHOD[r.method], r10: +(r["recall@10"] * 100).toFixed(2), r50: +(r["recall@50"] * 100).toFixed(2), mrr: r.mrr,
    err: r.ci?.["recall@10"] ? [(r["recall@10"] - r.ci["recall@10"][0]) * 100, (r.ci["recall@10"][1] - r["recall@10"]) * 100] : [0, 0],
  }));
  const allEv = a.evaluation.results.filter((r: any) => r.quality_filter && r.cohort === "all");
  const encoder = ["pool_upper_bound", "dense", "linear_tuned", "gbm"].map((m) => {
    const mm = (model: string) => m === "dense" ? get(allEv, `dense_${model}`, model) : get(allEv, m, model);
    return { name: m === "dense" ? "Dense only" : METHOD[m].replace("SupervisorMatch ", ""),
      MiniLM: +((mm("minilm")?.["recall@10"] || 0) * 100).toFixed(2), SPECTER: +((mm("specter")?.["recall@10"] || 0) * 100).toFixed(2) };
  });
  const qfCompare = ["gbm", "linear_tuned", "dense_minilm", "tfidf"].map((m) => ({
    name: METHOD[m], filtered: +((a.evaluation.results.find((r: any) => r.method === m && r.model === "minilm" && r.cohort === "all" && r.quality_filter)?.["recall@10"] || 0) * 100).toFixed(2),
    unfiltered: +((a.evaluation.results.find((r: any) => r.method === m && r.model === "minilm" && r.cohort === "all" && !r.quality_filter)?.["recall@10"] || 0) * 100).toFixed(2),
  }));
  const imp = Object.entries(a.evaluation.cohorts.gbm_feature_importance || {}).map(([k, v]: any) => ({ name: FEAT[k], v: +(v * 1000).toFixed(3) })).sort((x, y) => y.v - x.v);
  const wts = Object.entries(a.evaluation.cohorts.tuned_weights || {}).map(([k, v]: any) => ({ name: FEAT[k], v: +v.toFixed(2) })).sort((x, y) => y.v - x.v);
  const pkY = a.pk_yearly.map((r: any) => ({ ...r, net: r.inflow - r.outflow }));
  const status = Object.fromEntries(a.pk_status.map((s: any) => [s.status, s.n]));
  const linked = a.pk_status.reduce((s: number, r: any) => s + r.n, 0);
  const sens = (p: number, q: boolean) => a.pk_sensitivity.find((s: any) => s.min_persist === p && s.quality_filter === q)?.n || 0;
  const tot = (p: number, q: boolean) => a.mobility_totals.find((s: any) => s.min_persist === p && s.quality_filter === q)?.moves || 0;
  const career = a.pk_career; const early = career.filter((x: any) => x.career_age <= 5).reduce((s: number, x: any) => s + x.n, 0) / Math.max(1, career.reduce((s: number, x: any) => s + x.n, 0));
  const flip = pkY.find((r: any) => r.year >= 2015 && r.net < 0)?.year;
  const sc = a.scaling, runs64 = sc?.runs.filter((r: any) => r.partitions === 64) || [];
  const scaleRatio = runs64.length ? runs64.at(-1).total_s / runs64[0].total_s : 0;
  const dataRatio = runs64.length ? runs64.at(-1).input_rows / runs64[0].input_rows : 0;
  const recent3 = pkY.filter((r: any) => r.year >= 2023), prior3 = pkY.filter((r: any) => r.year >= 2017 && r.year <= 2019);
  const sum = (arr: any[], k: string) => arr.reduce((s, r) => s + r[k], 0);
  const topDest = a.pk_destinations.slice(0, 3).map((d: any) => countryName(d.country)).join(", ");

  return (
    <div className="fade-in">
      <header className="mb-2">
        <div className="label">Results analysis dashboard</div>
        <h1 className="h-display mt-1 text-4xl font-semibold">Everything the data shows</h1>
        <p className="mt-1 max-w-3xl text-muted">A complete analysis of the final build: the corpus, the researchers and their collaboration network,
          the supervisor-ranking evaluation, international mobility, topic trends and pipeline scalability. All figures are computed from the
          pinned OpenAlex sample ({fmt(b.rows_scanned)} works scanned, {fmt(b.files)} of {fmt(c.snapshot.total_files)} files).</p>
      </header>
      <nav className="sticky top-[57px] z-30 -mx-5 mb-4 flex gap-1 overflow-x-auto border-b border-line bg-paper/95 px-5 py-2 backdrop-blur">
        {SECTIONS.map(([id, l]) => <a key={id} href={`#${id}`} className="shrink-0 rounded-lg px-3 py-1.5 text-sm text-muted hover:bg-white hover:text-accent">{l}</a>)}
      </nav>

      {/* ------------------------------------------------ KEY FINDINGS */}
      <div id="findings" className="scroll-mt-28 grid gap-3 md:grid-cols-2 lg:grid-cols-4">
        {[
          ["Ranking quality", `${pct(gbm["recall@10"])} Recall@10`, `${fmt(gbm["recall@10"] / tfidf["recall@10"], 1)}× TF-IDF keyword search (${pct(tfidf["recall@10"])}) and far above citation ranking (${pct(cit["recall@10"])}), on ${fmt(gbm.n)} test students.`, TEAL],
          ["Pakistan brain drain", flip ? `Net negative since ${flip}` : "Net flow", `${fmt(sum(recent3, "outflow"))} left vs ${fmt(sum(recent3, "inflow"))} arrived in 2023–25; in 2017–19 it was ${fmt(sum(prior3, "outflow"))} vs ${fmt(sum(prior3, "inflow"))}. Top destinations: ${topDest}.`, ROSE],
          ["Who moves", `${pct(early, 0)} early-career`, `of moves abroad happen within 5 years of a researcher's first paper; COMSATS and NUST supply ${pct((a.pk_origin_unis[0].n + a.pk_origin_unis[1].n) / sens(2, true), 0)} of departures.`, AMBER],
          ["Scales sub-linearly", `${fmt(dataRatio, 0)}× data → ${fmt(scaleRatio, 1)}× time`, `Silver + gold on ${fmt(runs64.at(-1)?.input_rows)} works took ${fmt(runs64.at(-1)?.total_s)} s on an 8 GB laptop.`, INK],
        ].map(([t, v, d, col]) => (
          <div key={t as string} className="card p-5" style={{ borderTop: `4px solid ${col}` }}>
            <div className="label">{t}</div><div className="h-display mt-1 text-2xl font-semibold" style={{ color: col as string }}>{v}</div>
            <p className="mt-2 text-sm text-muted">{d}</p>
          </div>
        ))}
      </div>

      {/* ------------------------------------------------ 1 DATA */}
      <H id="data" n="Section 1" title="The data" sub="What was processed, how it is distributed over time and topics, and how citations and team sizes behave." />
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-6">
        <Stat label="Snapshot works" value={fmt(c.snapshot.total_records / 1e6, 1) + "M"} sub={`${fmt(c.snapshot.total_bytes / 1e9)} GB pinned`} />
        <Stat label="Works scanned" value={fmt(b.rows_scanned / 1e6, 1) + "M"} sub={`${pct(b.rows_scanned / c.snapshot.total_records)} of OpenAlex`} />
        <Stat label="CS works (silver)" value={fmt(c.works / 1e6, 2) + "M"} sub={`${pct(c.in_scope / c.works, 0)} embeddable`} tone="accent" />
        <Stat label="Citation edges" value={fmt(c.tables["silver.citations"] / 1e6, 1) + "M"} />
        <Stat label="Institutions" value={fmt(c.institutions)} sub={`${c.countries} countries`} />
        <Stat label="Bytes downloaded" value={pct(b.bytes_read / 110.4e9, 0)} sub={`${fmt(b.bytes_read / 1e9, 1)} GB via column pruning`} tone="amber" />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Section title="Computer-science works per year" sub="All CS works vs. in-scope works (2015+, English, abstract) used for matching">
          <ResponsiveContainer width="100%" height={260}>
            <AreaChart data={a.works_by_year}><CartesianGrid stroke="#eee" vertical={false} /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} tickFormatter={(v) => fmt(v / 1000) + "k"} />
              <Tooltip formatter={(v: any) => fmt(v)} /><Legend />
              <Area dataKey="works" name="all CS works" stroke={GREY} fill={GREY} fillOpacity={0.25} />
              <Area dataKey="in_scope" name="in scope" stroke={TEAL} fill={TEAL} fillOpacity={0.35} /></AreaChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Subfields" sub="Share of CS works by OpenAlex subfield">
          <HBar data={a.subfields} k="works" label="name" color={TEAL} height={260} width={190} />
        </Section>
        <Section title="Citation distribution" sub="Works by number of citations received">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={a.citations_dist}><CartesianGrid stroke="#eee" vertical={false} /><XAxis dataKey="bucket" fontSize={11} /><YAxis fontSize={11} tickFormatter={(v) => fmt(v / 1000) + "k"} />
              <Tooltip formatter={(v: any) => fmt(v)} /><Bar dataKey="works" fill={AMBER} radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer>
          <Insight>Citations are extremely skewed: the top 1% of papers receive <b>{pct(a.citation_concentration_top1pct, 0)}</b> of all citations (mean {fmt(c.mean_citations, 1)} per paper). That is why raw citation count is a poor way to choose a supervisor.</Insight>
        </Section>
        <Section title="Team size" sub="Authors per paper, and how the average changed over time">
          <div className="grid grid-cols-2 gap-2">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={a.team_size}><XAxis dataKey="bucket" fontSize={10} /><YAxis fontSize={10} tickFormatter={(v) => fmt(v / 1000) + "k"} /><Tooltip formatter={(v: any) => fmt(v)} />
                <Bar dataKey="works" fill={BLUE} radius={[3, 3, 0, 0]} /></BarChart>
            </ResponsiveContainer>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={a.team_size_trend}><XAxis dataKey="year" fontSize={10} /><YAxis fontSize={10} domain={["auto", "auto"]} /><Tooltip />
                <Line dataKey="mean_authors" name="mean authors" stroke={BLUE} strokeWidth={2} dot={false} /></LineChart>
            </ResponsiveContainer>
          </div>
          <Insight>Average team size rose from {a.team_size_trend[0]?.mean_authors} authors (2000) to {a.team_size_trend.at(-1)?.mean_authors} (2025): CS research is increasingly collaborative, which makes co-authorship networks informative.</Insight>
        </Section>
      </div>
      <Section className="mt-4" title="Most common research topics" sub="Top 15 OpenAlex topics by number of works">
        <HBar data={a.topics} k="works" label="name" color={INK} height={380} width={260} />
      </Section>

      {/* ------------------------------------------------ 2 RESEARCHERS */}
      <H id="researchers" n="Section 2" title="Researchers and supervisors" sub={`${fmt(c.researchers)} researchers profiled; ${fmt(c.candidates)} qualify as candidate supervisors (≥2 papers in 5 years, ≥1 as senior author).`} />
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Candidate supervisors" value={fmt(c.candidates)} sub={pct(c.candidates / c.researchers) + " of researchers"} tone="accent" />
        <Stat label="Median papers (5 yrs)" value={fmt(sup.median_recent)} sub="per supervisor" />
        <Stat label="With early-career mentees" value={pct(sup.share_with_mentees, 0)} tone="rose" sub={`mean early share ${pct(sup.mean_early_share, 0)}`} />
        <Stat label="With Pakistani co-authors" value={pct(sup.share_with_pk_ties)} tone="amber" />
        <Stat label="Mean topic shift" value={pct(sup.mean_topic_shift, 0)} sub="vs previous 5 years" />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Section title="Where researchers are based" sub="Researchers and candidate supervisors by current country">
          <ResponsiveContainer width="100%" height={340}>
            <BarChart data={a.researcher_countries.map((r: any) => ({ ...r, name: `${flag(r.country)} ${countryName(r.country)}` }))} layout="vertical" margin={{ left: 4 }}>
              <XAxis type="number" fontSize={10} tickFormatter={(v) => fmt(v / 1000) + "k"} /><YAxis type="category" dataKey="name" width={140} fontSize={10.5} interval={0} />
              <Tooltip formatter={(v: any) => fmt(v)} /><Legend />
              <Bar dataKey="researchers" fill={GREY} radius={[0, 3, 3, 0]} /><Bar dataKey="supervisors" fill={TEAL} radius={[0, 3, 3, 0]} /></BarChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Largest CS institutions (2025)" sub="Active researchers in the latest year">
          <ol className="space-y-1.5 text-sm">{a.institutions.map((x: any, i: number) => (
            <li key={x.inst_id} className="flex justify-between gap-2"><Link href={`/institution/${x.inst_id}`} className="truncate hover:text-accent">{i + 1}. {flag(x.country)} {x.name}</Link><span className="text-muted">{fmt(x.researchers)}</span></li>))}</ol>
        </Section>
        <Section title="Activity of all researchers" sub="Papers in the last five years">
          <ResponsiveContainer width="100%" height={230}>
            <BarChart data={a.activity_dist}><XAxis dataKey="bucket" fontSize={11} /><YAxis fontSize={11} tickFormatter={(v) => fmt(v / 1000) + "k"} /><Tooltip formatter={(v: any) => fmt(v)} />
              <Bar dataKey="researchers" fill={BLUE} radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer>
          <Insight>Most profiles have 0–1 recent papers (one-off or inactive authors), which is why candidate supervisors are restricted to researchers with sustained, senior output.</Insight>
        </Section>
        <Section title="Supervisor impact and mentorship" sub="h-index (left) and early-career share of senior papers (right), candidates only">
          <div className="grid grid-cols-2 gap-2">
            <ResponsiveContainer width="100%" height={230}>
              <BarChart data={a.hindex_dist}><XAxis dataKey="bucket" fontSize={10} /><YAxis fontSize={10} tickFormatter={(v) => fmt(v / 1000) + "k"} /><Tooltip formatter={(v: any) => fmt(v)} />
                <Bar dataKey="supervisors" fill={INK} radius={[3, 3, 0, 0]} /></BarChart>
            </ResponsiveContainer>
            <ResponsiveContainer width="100%" height={230}>
              <BarChart data={a.mentorship_dist.map((m: any) => ({ ...m, bin: `${Math.round(m.bin * 100)}%` }))}><XAxis dataKey="bin" fontSize={10} /><YAxis fontSize={10} tickFormatter={(v) => fmt(v / 1000) + "k"} />
                <Tooltip formatter={(v: any) => fmt(v)} /><Bar dataKey="supervisors" fill={ROSE} radius={[3, 3, 0, 0]} /></BarChart>
            </ResponsiveContainer>
          </div>
        </Section>
        <Section title="Pakistani universities by CS research size (2025)">
          <ol className="space-y-1.5 text-sm">{a.pk_institutions.map((x: any, i: number) => (
            <li key={x.inst_id} className="flex justify-between gap-2"><Link href={`/institution/${x.inst_id}`} className="truncate hover:text-accent">{i + 1}. {x.name}</Link><span className="text-muted">{fmt(x.researchers)}</span></li>))}</ol>
        </Section>
        <Section title="Countries whose supervisors already work with Pakistanis" sub="Supervisors (outside Pakistan) with ≥1 Pakistan-based co-author in the last 5 years">
          <HBar data={a.pk_ties_by_country.map((r: any) => ({ ...r, name: `${flag(r.country)} ${countryName(r.country)}` }))} k="supervisors_with_ties" label="name" color={AMBER} height={300} width={140} />
          <Insight>These are the most "Pakistan-friendly" supervisor pools: the regional-ties feature (C) boosts exactly these researchers in the Pakistan-friendly ranking preset.</Insight>
        </Section>
      </div>
      <Section className="mt-4" title="Data quality: author-profile flags" sub="Profiles flagged as likely merged identities (excluded when the quality filter is on)">
        <div className="flex flex-wrap gap-6 text-sm">{a.quality.map((q: any) => <div key={q.reason}><div className="h-display text-2xl font-semibold">{fmt(q.n)}</div><div className="text-muted">{q.reason}</div></div>)}</div>
      </Section>

      {/* ------------------------------------------------ 3 NETWORK */}
      <H id="network" n="Section 3" title="The co-authorship network" sub="An undirected graph where researchers are nodes and an edge links two people who wrote a paper together (papers with ≤30 authors)." />
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Nodes (researchers)" value={fmt(net.nodes)} />
        <Stat label="Edges (collaborations)" value={fmt(net.edges)} tone="accent" />
        <Stat label="Mean co-authors" value={fmt(net.mean_degree, 1)} sub={`median ${fmt(net.median_degree)}`} />
        <Stat label="Most connected" value={fmt(net.max_degree)} sub="co-authors" />
        <Stat label="Repeat collaborations" value={pct(net.repeat_share, 0)} sub="pairs with >1 joint paper" />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Section title="Degree distribution" sub="How many distinct co-authors researchers have">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={a.degree_dist}><XAxis dataKey="bucket" fontSize={11} /><YAxis fontSize={11} tickFormatter={(v) => fmt(v / 1000) + "k"} /><Tooltip formatter={(v: any) => fmt(v)} />
              <Bar dataKey="researchers" fill={TEAL} radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer>
          <Insight>A heavy-tailed network: most researchers have a handful of co-authors while a few hubs have hundreds. Network proximity turned out to be the strongest single predictor of who a student ends up working with (Section 4).</Insight>
        </Section>
        <Section title="Most collaborative researchers" sub="Distinct co-authors in the sample (quality-filtered)">
          <ol className="space-y-1.5 text-sm">{a.top_collaborators.map((x: any, i: number) => (
            <li key={x.author_id} className="flex justify-between gap-2"><Link href={`/researcher/${x.author_id}`} className="truncate hover:text-accent">{i + 1}. {flag(x.country)} {x.name} <span className="text-muted">· {x.institution}</span></Link><span className="text-muted">{fmt(x.coauthors)}</span></li>))}</ol>
        </Section>
      </div>

      {/* ------------------------------------------------ 4 RANKING */}
      <H id="ranking" n="Section 4" title="Supervisor ranking: does it work?" sub={`Historical move prediction: using only data before ${a.evaluation.T_test}, retrieve the new senior collaborator each early-career researcher actually worked with in ${a.evaluation.T_test}–${a.evaluation.T_test + 2}. Tuned on the ${a.evaluation.T_val} cutoff; 95% bootstrap CIs.`} />
      <div className="mt-3 inline-flex rounded-xl border border-line bg-white p-1">
        {[["all", "All students"], ["pakistan", "Pakistan-linked"]].map(([k, l]) => (
          <button key={k} onClick={() => setCohort(k)} className={`rounded-lg px-3 py-1.5 text-sm ${cohort === k ? "bg-accent text-white" : "text-muted"}`}>{l}</button>))}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Test students" value={fmt(gbm.n)} sub={`${fmt(a.evaluation.cohorts["qf=True"].candidates_test)} candidates`} />
        <Stat label="SupervisorMatch R@10" value={pct(gbm["recall@10"])} tone="accent" sub={gbm.ci?.["recall@10"] ? `CI ${pct(gbm.ci["recall@10"][0])}–${pct(gbm.ci["recall@10"][1])}` : ""} />
        <Stat label="TF-IDF R@10" value={pct(tfidf["recall@10"])} />
        <Stat label="MRR gain vs TF-IDF" value={`${fmt(gbm.mrr / Math.max(tfidf.mrr, 1e-6), 1)}×`} tone="amber" sub={`${fmt(gbm.mrr, 3)} vs ${fmt(tfidf.mrr, 3)}`} />
        <Stat label="Retrieval ceiling" value={pct(pool["recall@10"])} sub="true supervisor in the 1,000-pool" />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Section title="Recall@10 and Recall@50 by method">
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={evChart} layout="vertical" margin={{ left: 10 }}>
              <CartesianGrid horizontal={false} stroke="#eee" /><XAxis type="number" unit="%" fontSize={11} /><YAxis type="category" dataKey="name" width={190} fontSize={10.5} interval={0} />
              <Tooltip /><Legend />
              <Bar dataKey="r10" name="Recall@10 (%)" fill={TEAL} radius={[0, 3, 3, 0]}><ErrorBar dataKey="err" width={4} stroke={INK} /></Bar>
              <Bar dataKey="r50" name="Recall@50 (%)" fill="#9fd1ca" radius={[0, 3, 3, 0]} /></BarChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Full results table">
          <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="py-1">Method</th><th className="text-right">R@10</th><th className="text-right">R@50</th><th className="text-right">MRR</th><th className="text-right">nDCG@10</th></tr></thead>
            <tbody>{evM.sort((x: any, y: any) => y.mrr - x.mrr).map((r: any) => (
              <tr key={r.method} className={`border-t border-line ${["gbm", "linear_tuned", "linear_default"].includes(r.method) ? "font-semibold" : ""}`}>
                <td className="py-1.5">{METHOD[r.method]}</td><td className="text-right">{pct(r["recall@10"])}</td><td className="text-right">{pct(r["recall@50"])}</td>
                <td className="text-right">{fmt(r.mrr, 3)}</td><td className="text-right">{fmt(r["ndcg@10"], 3)}</td></tr>))}</tbody></table>
          <p className="mt-2 text-xs text-muted">Random ranking would give {pct(10 / a.evaluation.cohorts["qf=True"].candidates_test, 3)} Recall@10.</p>
        </Section>
        <Section title="What drives the prediction" sub="Boosted-model permutation importance (×10⁻³) and linear weights tuned on 2020">
          <div className="grid grid-cols-2 gap-2">
            <HBar data={imp} k="v" label="name" color={INK} height={260} width={95} />
            <HBar data={wts} k="v" label="name" color={TEAL} height={260} width={95} />
          </div>
          <Insight>Topic fit decides who is relevant; collaboration-graph signals (network proximity, citations) best predict who a student actually joins. Mentorship and regional ties matter little for prediction, but remain useful user preferences.</Insight>
        </Section>
        <div className="space-y-4">
          <Section title="Encoder comparison" sub="Recall@10 (%) with MiniLM vs SPECTER embeddings, same students">
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={encoder}><XAxis dataKey="name" fontSize={10.5} /><YAxis fontSize={10} unit="%" /><Tooltip /><Legend />
                <Bar dataKey="MiniLM" fill={TEAL} radius={[3, 3, 0, 0]} /><Bar dataKey="SPECTER" fill={AMBER} radius={[3, 3, 0, 0]} /></BarChart>
            </ResponsiveContainer>
          </Section>
          <Section title="Robustness to the author-quality filter" sub="Recall@10 (%) with and without excluding flagged profiles">
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={qfCompare}><XAxis dataKey="name" fontSize={9.5} /><YAxis fontSize={10} unit="%" /><Tooltip /><Legend />
                <Bar dataKey="filtered" fill={TEAL} radius={[3, 3, 0, 0]} /><Bar dataKey="unfiltered" fill={GREY} radius={[3, 3, 0, 0]} /></BarChart>
            </ResponsiveContainer>
          </Section>
        </div>
      </div>
      <Insight>On {fmt(gbm.n)} {cohort === "pakistan" ? "Pakistan-linked " : ""}students, SupervisorMatch reaches {pct(gbm["recall@10"])} Recall@10 versus {pct(tfidf["recall@10"])} for keyword search and {pct(cit["recall@10"])} for citation ranking, and the ordering holds with and without the quality filter. The {pct(pool["recall@10"], 0)} retrieval ceiling shows the main headroom: denser profiles from the full snapshot.</Insight>

      {/* ------------------------------------------------ 5 MOBILITY */}
      <H id="mobility" n="Section 5" title="International mobility" sub="Moves inferred from each researcher's modal affiliation country per year; a move must persist ≥2 active years (quality-filtered unless noted)." />
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Moves worldwide" value={fmt(tot(2, false))} sub={`${fmt(tot(2, true))} quality-filtered`} />
        <Stat label="Pakistan-linked researchers" value={fmt(linked)} />
        <Stat label="Left Pakistan" value={fmt((status["left Pakistan"] || 0) + (status["left and returned"] || 0))} tone="rose" sub={`${pct(((status["left Pakistan"] || 0) + (status["left and returned"] || 0)) / linked)} ever left`} />
        <Stat label="Returned after leaving" value={fmt(status["left and returned"] || 0)} tone="accent" />
        <Stat label="Joined from abroad" value={fmt(status["joined Pakistan from abroad"] || 0)} sub="mostly returning PhDs" />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Section title="Pakistan: moves out vs. in, per year">
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={pkY}><CartesianGrid stroke="#eee" vertical={false} /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
              <Bar dataKey="outflow" name="left" fill={ROSE} radius={[3, 3, 0, 0]} /><Bar dataKey="inflow" name="arrived / returned" fill={TEAL} radius={[3, 3, 0, 0]} />
              <Line dataKey="net" name="net" stroke={INK} strokeWidth={2} dot={false} /></ComposedChart>
          </ResponsiveContainer>
          <Insight>Brain circulation turned into net loss: inflows exceeded outflows until 2020, but since {flip} more researchers leave than arrive, reaching {fmt(sum(recent3, "inflow") - sum(recent3, "outflow"))} net over 2023–25.</Insight>
        </Section>
        <Section title="Where they go and where returnees come from">
          <div className="grid grid-cols-2 gap-2">
            <HBar data={a.pk_destinations.slice(0, 10).map((r: any) => ({ ...r, name: countryName(r.country) }))} k="n" label="name" color={ROSE} height={290} width={95} />
            <HBar data={a.pk_sources.slice(0, 10).map((r: any) => ({ ...r, name: countryName(r.country) }))} k="n" label="name" color={TEAL} height={290} width={95} />
          </div>
          <p className="mt-1 text-xs text-muted">Left: destinations of researchers leaving Pakistan · Right: origins of researchers moving to Pakistan.</p>
        </Section>
        <Section title="Career stage at the move" sub="Years since first publication">
          <ResponsiveContainer width="100%" height={230}>
            <BarChart data={career}><XAxis dataKey="career_age" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Bar dataKey="n" name="researchers" fill={AMBER} radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Origin universities and fields of movers">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <ol className="space-y-1">{a.pk_origin_unis.map((x: any, i: number) => <li key={x.name} className="flex justify-between gap-2"><span className="truncate">{i + 1}. {x.name}</span><span className="text-muted">{x.n}</span></li>)}</ol>
            <ol className="space-y-1">{a.pk_subfields.map((x: any, i: number) => <li key={x.name} className="flex justify-between gap-2"><span className="truncate">{i + 1}. {x.name}</span><span className="text-muted">{x.n}</span></li>)}</ol>
          </div>
        </Section>
        <Section title="Global net gainers and losers" sub="Inflow minus outflow of researchers, countries with ≥300 moves">
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={[...a.net_countries.slice(0, 6), ...a.net_countries.slice(-6)].map((r: any) => ({ ...r, name: `${flag(r.country)} ${countryName(r.country)}` }))} layout="vertical" margin={{ left: 4 }}>
              <XAxis type="number" fontSize={10} /><YAxis type="category" dataKey="name" width={130} fontSize={10.5} interval={0} /><Tooltip formatter={(v: any) => fmt(v)} />
              <Bar dataKey="net" radius={[0, 3, 3, 0]} fill={TEAL} /></BarChart>
          </ResponsiveContainer>
          <Insight>China is by far the largest net gainer of CS researchers (+{fmt(a.net_countries[0].net)}) and the United States the largest net loser in this sample, consistent with the return of Chinese researchers from abroad.</Insight>
        </Section>
        <Section title="Largest global corridors">
          <ol className="space-y-1 text-sm">{a.corridors.map((x: any, i: number) => (
            <li key={i} className="flex justify-between"><span>{i + 1}. {flag(x.src)} {countryName(x.src)} → {flag(x.dst)} {countryName(x.dst)}</span><span className="text-muted">{fmt(x.n)}</span></li>))}</ol>
        </Section>
      </div>
      <Section className="mt-4" title="Sensitivity analysis" sub="Moves out of Pakistan under each persistence rule, with and without the author-quality filter">
        <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th className="py-1">Rule</th><th className="text-right">Unfiltered</th><th className="text-right">Filtered</th><th className="text-right">Removed by filter</th><th className="text-right">World moves (unfiltered)</th></tr></thead>
          <tbody>{[1, 2, 3].map((pr) => (
            <tr key={pr} className="border-t border-line"><td className="py-1.5">≥{pr} active year{pr > 1 ? "s" : ""}</td><td className="text-right">{fmt(sens(pr, false))}</td><td className="text-right">{fmt(sens(pr, true))}</td>
              <td className="text-right">{pct(1 - sens(pr, true) / Math.max(1, sens(pr, false)))}</td><td className="text-right">{fmt(tot(pr, false))}</td></tr>))}</tbody></table>
        <Insight>The persistence rule matters far more than the quality filter (≥2 years removes {pct(1 - sens(2, false) / sens(1, false), 0)} of one-year moves; the filter removes only 3–4%), and the main trends hold under every variant.</Insight>
      </Section>

      {/* ------------------------------------------------ 6 TOPICS */}
      <H id="topics" n="Section 6" title="Research topics" sub="Steady-growth topics (2023–25 vs 2020–22), excluding OpenAlex re-labelling spikes." />
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {[["Rising worldwide", a.rising_global, TEAL], ["Rising in Pakistan-affiliated papers", a.rising_pk, AMBER]].map(([t, rows, col]: any) => (
          <Section key={t} title={t}>
            <HBar data={rows.map((r: any) => ({ ...r, g: +r.growth.toFixed(2) }))} k="g" label="topic_name" color={col} height={320} width={220} fmtLabel={(s: string) => s.length > 34 ? s.slice(0, 33) + "…" : s} />
            <p className="text-xs text-muted">Bars show the growth multiple (recent ÷ earlier papers).</p>
          </Section>))}
      </div>
      <Section className="mt-4" title="Pakistan's share of CS output in the sample" sub="Papers with ≥1 Pakistani affiliation as % of all CS papers (inflated in early years by the API histories of Pakistan-linked authors)">
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={a.pk_share_by_year}><CartesianGrid stroke="#eee" vertical={false} /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} unit="%" /><Tooltip formatter={(v: any) => `${fmt(v, 2)}%`} />
            <Line dataKey="share" stroke={AMBER} strokeWidth={2} dot={false} /></LineChart>
        </ResponsiveContainer>
      </Section>

      {/* ------------------------------------------------ 7 SCALING */}
      <H id="scaling" n="Section 7" title="Pipeline performance and scalability" sub="Silver + gold Spark jobs on 10/25/50/100% random prefixes of the bronze data, and with 16/64/200 shuffle partitions (Apple M1, 8 GB)." />
      {sc && (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <Section title="Runtime vs input size">
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={runs64.map((r: any) => ({ ...r, m: +(r.input_rows / 1e6).toFixed(1), linear: +(runs64[0].total_s * r.input_rows / runs64[0].input_rows).toFixed(0) }))}>
                <CartesianGrid stroke="#eee" /><XAxis dataKey="m" fontSize={11} unit="M" /><YAxis fontSize={11} unit="s" /><Tooltip /><Legend />
                <Line dataKey="silver_s" name="silver" stroke={TEAL} strokeWidth={2} /><Line dataKey="gold_s" name="gold" stroke={AMBER} strokeWidth={2} />
                <Line dataKey="total_s" name="total" stroke={INK} strokeWidth={2} /><Line dataKey="linear" name="linear growth" stroke={GREY} strokeDasharray="5 4" dot={false} /></LineChart>
            </ResponsiveContainer>
          </Section>
          <Section title="Shuffle volume and partitions">
            <div className="grid grid-cols-2 gap-2">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={runs64.map((r: any) => ({ name: `${r.fraction * 100}%`, gb: +(r.shuffle_mb / 1000).toFixed(1) }))}><XAxis dataKey="name" fontSize={11} /><YAxis fontSize={10} unit=" GB" /><Tooltip />
                  <Bar dataKey="gb" name="shuffle GB" fill={BLUE} radius={[3, 3, 0, 0]} /></BarChart>
              </ResponsiveContainer>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={sc.runs.filter((r: any) => r.fraction === 1).map((r: any) => ({ name: `${r.partitions} parts`, s: r.total_s }))}><XAxis dataKey="name" fontSize={11} /><YAxis fontSize={10} unit="s" /><Tooltip />
                  <Bar dataKey="s" name="total seconds" fill={INK} radius={[3, 3, 0, 0]} /></BarChart>
              </ResponsiveContainer>
            </div>
          </Section>
          <Section title="Time per pipeline stage (final run)">
            <HBar data={a.pipeline_seconds.map((r: any) => ({ ...r, min: +(r.seconds / 60).toFixed(1) }))} k="min" label="stage" color={TEAL} height={260} width={90} />
            <p className="text-xs text-muted">Minutes. Embedding (~65 min for 535,800 new abstracts) ran outside this log; bronze streaming took ~4.5 h, bound by network speed.</p>
          </Section>
          <Section title="Scaling table">
            <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr><th>Sample</th><th>Parts</th><th className="text-right">Works</th><th className="text-right">Silver s</th><th className="text-right">Gold s</th><th className="text-right">Total s</th></tr></thead>
              <tbody>{sc.runs.map((r: any, i: number) => (<tr key={i} className="border-t border-line"><td className="py-1">{r.fraction * 100}%</td><td>{r.partitions}</td><td className="text-right">{fmt(r.input_rows)}</td>
                <td className="text-right">{fmt(r.silver_s, 1)}</td><td className="text-right">{fmt(r.gold_s, 1)}</td><td className="text-right">{fmt(r.total_s, 1)}</td></tr>))}</tbody></table>
            <Insight>{fmt(dataRatio, 0)}× more data took {fmt(scaleRatio, 1)}× longer (sub-linear) while shuffle grew linearly; 200 partitions was slowest on 4 cores due to task overhead.</Insight>
          </Section>
        </div>
      )}
    </div>
  );
}
