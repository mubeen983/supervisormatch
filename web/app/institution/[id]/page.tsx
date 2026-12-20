"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "@/lib/api";
import { countryName, flag } from "@/lib/countries";
import { ErrorBox, Section, Spinner, Stat } from "@/components/ui";

export default function Institution({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api(`/institution/${id}`).then(setD).catch((e) => setErr(e.message)); }, [id]);
  if (err) return <ErrorBox error={err} />;
  if (!d) return <Spinner />;
  const tr = d.trajectory.filter((t: any) => t.year >= 2005);
  const last5 = tr.filter((t: any) => t.year >= 2021);
  const prev5 = tr.filter((t: any) => t.year >= 2016 && t.year < 2021);
  const s = (a: any[], k: string) => a.reduce((x, y) => x + y[k], 0);
  const growth = s(prev5, "author_works") ? (s(last5, "author_works") / s(prev5, "author_works") - 1) * 100 : null;
  return (
    <div className="fade-in space-y-6">
      <header>
        <div className="label">Institution · {d.type || "organisation"}</div>
        <h1 className="h-display mt-1 text-4xl font-semibold">{flag(d.country)} {d.name}</h1>
        <p className="text-muted">{countryName(d.country)}</p>
      </header>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Active CS researchers (latest year)" value={fmt(tr.at(-1)?.researchers)} />
        <Stat label="Author-papers, 2021–25" value={fmt(s(last5, "author_works"))} />
        <Stat label="Growth vs 2016–20" value={growth == null ? "–" : `${growth > 0 ? "+" : ""}${fmt(growth)}%`} tone={growth && growth > 0 ? "accent" : "rose"} />
        <Stat label="Researchers profiled here" value={d.people.length} sub="current affiliation" />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Section title="Lab trajectory" sub="Is CS research here growing? Researchers and author-papers per year">
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={tr}><CartesianGrid vertical={false} stroke="#eee" /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
              <Area dataKey="author_works" name="author-papers" stroke="#0f766e" fill="#0f766e" fillOpacity={0.15} />
              <Area dataKey="researchers" name="active researchers" stroke="#b7791f" fill="#b7791f" fillOpacity={0.15} />
            </AreaChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Research strengths" sub="Topics of papers in the last five years">
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={d.topics.slice(0, 10)} layout="vertical"><XAxis type="number" hide /><YAxis type="category" dataKey="topic_name" width={180} fontSize={10.5} />
              <Tooltip /><Bar dataKey="n_works" fill="#0f766e" radius={[0, 3, 3, 0]} /></BarChart>
          </ResponsiveContainer>
        </Section>
      </div>
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Section title="Researchers" sub="Currently affiliated, by recent activity">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted"><tr><th className="py-1">Name</th><th>Main topic</th><th className="text-right">Papers (5y)</th><th className="text-right">Mentees</th><th className="text-right">h</th></tr></thead>
            <tbody>{d.people.map((r: any) => (
              <tr key={r.author_id} className="border-t border-line">
                <td className="py-1.5"><Link className="hover:text-accent" href={`/researcher/${r.author_id}`}>{r.author_name}</Link></td>
                <td className="max-w-56 truncate text-xs text-muted">{r.top_topics?.[0]?.topic_name}</td>
                <td className="text-right">{r.n_recent}</td><td className="text-right">{r.n_mentees_recent}</td><td className="text-right">{r.h_index}</td>
              </tr>))}</tbody>
          </table>
        </Section>
        <Section title="Talent flows" sub="International moves into and out of this institution">
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div><div className="label mb-1">Arrived from</div>{d.inflow.length ? d.inflow.map((x: any) => <div key={x.country}>{flag(x.country)} {countryName(x.country)} <span className="text-muted">({x.n})</span></div>) : <span className="text-muted">none detected</span>}</div>
            <div><div className="label mb-1">Left for</div>{d.outflow.length ? d.outflow.map((x: any) => <div key={x.country}>{flag(x.country)} {countryName(x.country)} <span className="text-muted">({x.n})</span></div>) : <span className="text-muted">none detected</span>}</div>
          </div>
        </Section>
      </div>
    </div>
  );
}
