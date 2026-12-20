"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "@/lib/api";
import { ALL_COUNTRIES, countryName, flag } from "@/lib/countries";
import Sankey from "@/components/Sankey";
import WorldMap from "@/components/WorldMap";
import { Section, Spinner, Stat, Tabs, Toggle } from "@/components/ui";

export default function Mobility() {
  const [country, setCountry] = useState("PK");
  const [persist, setPersist] = useState("2");
  const [quality, setQuality] = useState(true);
  const [since, setSince] = useState(2005);
  const [d, setD] = useState<any>(null);
  const [movers, setMovers] = useState<any[]>([]);
  const [sens, setSens] = useState<any[]>([]);
  const [dir, setDir] = useState("out");

  useEffect(() => {
    setD(null);
    api(`/mobility/summary?country=${country}&persist=${persist}&quality=${quality}&since=${since}`).then(setD);
    api(`/mobility/sensitivity?country=${country}`).then(setSens);
  }, [country, persist, quality, since]);
  useEffect(() => { api(`/mobility/movers?limit=60`).then(setMovers); }, []);

  const isPK = country === "PK";
  const status = Object.fromEntries((d?.status || []).map((s: any) => [s.status, s.n]));
  const left = (status["left Pakistan"] || 0) + (status["left and returned"] || 0);
  const linked = Object.values(status).reduce((a: number, b: any) => a + b, 0) as number;
  const yearly = (d?.yearly || []).map((y: any) => ({ ...y, net: y.inflow - y.outflow }));

  return (
    <div className="fade-in space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="label">Academic mobility observatory</div>
          <h1 className="h-display mt-1 text-4xl font-semibold">{flag(country)} {isPK ? "Where Pakistan's researchers go" : `Researcher mobility: ${countryName(country)}`}</h1>
          <p className="mt-1 max-w-3xl text-muted">International moves inferred from year-by-year modal affiliation countries in computer science publications.
            A move counts only if the new country holds for at least {persist} active year{persist === "1" ? "" : "s"}.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select className="input !w-56" value={country} onChange={(e) => setCountry(e.target.value)}>
            {ALL_COUNTRIES.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
          </select>
          <Tabs value={persist} onChange={setPersist} tabs={[["1", "≥1 yr"], ["2", "≥2 yrs"], ["3", "≥3 yrs"]]} />
          <Toggle checked={quality} onChange={setQuality} label="Author-quality filter" />
          <select className="input !w-32" value={since} onChange={(e) => setSince(Number(e.target.value))}>
            {[2000, 2005, 2010, 2015, 2020].map((y) => <option key={y} value={y}>since {y}</option>)}
          </select>
        </div>
      </header>

      {!d ? <Spinner /> : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="Moves out" value={fmt(d.total_out)} tone="rose" sub={`to ${d.destinations.length} countries`} />
            <Stat label="Moves in" value={fmt(d.total_in)} tone="accent" sub={`from ${d.sources.length} countries`} />
            <Stat label="Net flow" value={`${d.total_in - d.total_out > 0 ? "+" : ""}${fmt(d.total_in - d.total_out)}`} sub="in minus out" />
            {isPK ? <>
              <Stat label="Pakistan-linked researchers" value={fmt(linked)} sub="any Pakistani affiliation" />
              <Stat label="Ever left" value={`${fmt((left / Math.max(1, linked)) * 100, 1)}%`} tone="amber"
                sub={`${fmt(status["left and returned"] || 0)} of them came back`} />
            </> : <>
              <Stat label="Top destination" value={d.destinations[0] ? `${flag(d.destinations[0].country)} ${d.destinations[0].country}` : "–"} />
              <Stat label="Top source" value={d.sources[0] ? `${flag(d.sources[0].country)} ${d.sources[0].country}` : "–"} />
            </>}
          </div>

          <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
            <Section title={dir === "out" ? "Destinations" : "Where arrivals come from"} sub="Click a country to explore its own flows"
              right={<Tabs value={dir} onChange={setDir} tabs={[["out", "Outflow"], ["in", "Inflow"]]} />}>
              <WorldMap values={dir === "out" ? d.destinations : d.sources} highlight={country} onPick={setCountry} label="researchers" />
            </Section>
            <Section title={dir === "out" ? "Top destination countries" : "Top source countries"}>
              <ResponsiveContainer width="100%" height={360}>
                <BarChart data={(dir === "out" ? d.destinations : d.sources).slice(0, 12).map((x: any) => ({ ...x, name: `${flag(x.country)} ${countryName(x.country)}` }))} layout="vertical">
                  <XAxis type="number" hide /><YAxis type="category" dataKey="name" width={150} fontSize={11} />
                  <Tooltip /><Bar dataKey="n" name="researchers" fill={dir === "out" ? "#b4436c" : "#0f766e"} radius={[0, 3, 3, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Section>
          </div>

          <Section title="Flows over time" sub="Researchers moving out of and into the country each year (by first year at the destination)">
            <ResponsiveContainer width="100%" height={300}>
              <ComposedChart data={yearly}><CartesianGrid vertical={false} stroke="#eee" /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
                <Bar dataKey="outflow" name="moved out" fill="#b4436c" radius={[3, 3, 0, 0]} />
                <Bar dataKey="inflow" name="moved in / returned" fill="#0f766e" radius={[3, 3, 0, 0]} />
                <Line dataKey="net" name="net" stroke="#17212b" dot={false} strokeWidth={2} />
              </ComposedChart>
            </ResponsiveContainer>
          </Section>

          {isPK && (
            <>
              <Section title="From which Pakistani universities, to which countries" sub="Top 8 origin institutions × top 8 destinations">
                <Sankey links={d.sankey} />
              </Section>
              <div className="grid gap-6 lg:grid-cols-3">
                <Section title="Career stage at the move" sub="Years since first publication">
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={d.career_stage}><CartesianGrid vertical={false} stroke="#eee" /><XAxis dataKey="career_age" fontSize={11} /><YAxis fontSize={11} /><Tooltip />
                      <Bar dataKey="n" name="researchers" fill="#b7791f" radius={[3, 3, 0, 0]} /></BarChart>
                  </ResponsiveContainer>
                </Section>
                <Section title="Who leaves, by field" sub="Main subfield of researchers who moved abroad">
                  <ul className="space-y-1.5 text-sm">{d.subfields.map((s: any) => {
                    const m = d.subfields[0].n;
                    return <li key={s.subfield}><div className="flex justify-between"><span className="truncate">{s.subfield}</span><span className="text-muted">{s.n}</span></div>
                      <div className="h-1.5 rounded-full bg-line"><div className="h-1.5 rounded-full bg-accent" style={{ width: `${(s.n / m) * 100}%` }} /></div></li>;
                  })}</ul>
                </Section>
                <Section title="What happened to Pakistan-linked researchers" sub="By first and latest affiliation country">
                  <ul className="space-y-2 text-sm">{(d.status || []).map((s: any) => (
                    <li key={s.status} className="flex justify-between"><span>{s.status}</span><b>{fmt(s.n)}</b></li>))}</ul>
                  <p className="mt-3 text-xs text-muted">Most &ldquo;stayed&rdquo; researchers appear only in Pakistani papers inside this sample, so &ldquo;ever left&rdquo; is a lower bound.</p>
                </Section>
              </div>
              <div className="grid gap-6 lg:grid-cols-2">
                <Section title="Top destination institutions">
                  <ol className="space-y-1 text-sm">{d.dest_institutions.map((x: any, i: number) => (
                    <li key={x.inst_id} className="flex justify-between gap-2"><Link className="truncate hover:text-accent" href={`/institution/${x.inst_id}`}>{i + 1}. {flag(x.country)} {x.name}</Link><span className="text-muted">{x.n}</span></li>))}</ol>
                </Section>
                <Section title="Pakistani universities losing the most researchers">
                  <ol className="space-y-1 text-sm">{d.origin_institutions.map((x: any, i: number) => (
                    <li key={x.inst_id} className="flex justify-between gap-2"><Link className="truncate hover:text-accent" href={`/institution/${x.inst_id}`}>{i + 1}. {x.name}</Link><span className="text-muted">{x.n}</span></li>))}</ol>
                </Section>
              </div>
              <Section title="Recent movers" sub="Researchers whose modal country changed from Pakistan (quality-filtered, ≥2 years at destination)">
                <div className="overflow-x-auto"><table className="w-full text-sm">
                  <thead className="text-left text-xs text-muted"><tr><th className="py-1">Researcher</th><th>From</th><th>To</th><th>Year</th><th>Career yr</th><th>Field</th></tr></thead>
                  <tbody>{movers.map((m) => (
                    <tr key={m.author_id + m.move_year} className="border-t border-line">
                      <td className="py-1.5"><Link className="hover:text-accent" href={`/researcher/${m.author_id}`}>{m.author_name || m.author_id}</Link></td>
                      <td className="max-w-52 truncate text-xs">{m.from_inst_name}</td>
                      <td className="max-w-52 truncate text-xs">{flag(m.to_country)} {m.to_inst_name || countryName(m.to_country)}</td>
                      <td>{m.move_year}</td><td>{m.career_age}</td><td className="max-w-48 truncate text-xs text-muted">{m.main_subfield}</td>
                    </tr>))}</tbody>
                </table></div>
              </Section>
            </>
          )}

          <Section title="Sensitivity to data-quality choices" sub="Moves out of the country under each persistence rule, with and without the author-quality filter (all years)">
            <div className="grid grid-cols-3 gap-3">{[1, 2, 3].map((p) => {
              const a = sens.find((s) => s.min_persist === p && !s.quality_filter)?.moves_out || 0;
              const b = sens.find((s) => s.min_persist === p && s.quality_filter)?.moves_out || 0;
              return <div key={p} className="rounded-xl bg-paper p-3 text-sm"><div className="label">≥{p} active year{p > 1 ? "s" : ""}</div>
                <div className="mt-1">{fmt(a)} raw → <b>{fmt(b)}</b> filtered <span className="text-xs text-muted">({a ? fmt((1 - b / a) * 100, 1) : 0}% removed)</span></div></div>;
            })}</div>
          </Section>
        </>
      )}
    </div>
  );
}
