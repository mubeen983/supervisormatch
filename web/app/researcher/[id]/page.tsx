"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "@/lib/api";
import { countryName, flag } from "@/lib/countries";
import { useShortlist } from "@/lib/shortlist";
import ForceGraph from "@/components/ForceGraph";
import { ErrorBox, Section, Spinner, Stat } from "@/components/ui";

export default function Researcher({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [p, setP] = useState<any>(null);
  const [net, setNet] = useState<any>(null);
  const [err, setErr] = useState("");
  const [email, setEmail] = useState(false);
  const sl = useShortlist();
  useEffect(() => {
    setP(null); setNet(null);
    api(`/researcher/${id}`).then(setP).catch((e) => setErr(e.message));
    api(`/researcher/${id}/network`).then(setNet).catch(() => {});
  }, [id]);
  if (err) return <ErrorBox error={err} />;
  if (!p) return <Spinner />;

  const years = (p.all_years || []).filter((y: any) => y.year >= 2005);
  const instRuns = runs(p.institutions || []);
  return (
    <div className="fade-in space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="label">Researcher profile · {id}</div>
          <h1 className="h-display mt-1 text-4xl font-semibold">{p.author_name}</h1>
          <p className="mt-1 text-muted">
            {flag(p.cur_country)} {p.cur_inst_id ? <Link className="link" href={`/institution/${p.cur_inst_id}`}>{p.cur_inst_name}</Link> : p.cur_inst_name} · {countryName(p.cur_country)}
            {p.flagged && <span className="chip ml-2 !border-rose/40 !text-rose">possible merged profile: {p.flag_reason}</span>}
          </p>
          <div className="mt-3 flex flex-wrap gap-1.5">{(p.top_topics || []).map((t: any) => <span key={t.topic_name} className="chip">{t.topic_name}</span>)}</div>
        </div>
        <div className="flex gap-2">
          <button className={sl.has(id) ? "btn-primary" : "btn-ghost"} onClick={() => sl.toggle({ author_id: id, name: p.author_name,
            institution: p.cur_inst_name, country: p.cur_country, n_recent: p.n_recent, h_index: p.h_index, n_mentees_recent: p.n_mentees_recent,
            topics: (p.top_topics || []).slice(0, 3).map((t: any) => t.topic_name) })}>{sl.has(id) ? "★ Shortlisted" : "☆ Shortlist"}</button>
          <button className="btn-ghost" onClick={() => setEmail(true)}>✉ Draft outreach email</button>
          <a className="btn-ghost" target="_blank" href={`https://openalex.org/${id}`}>OpenAlex ↗</a>
        </div>
      </header>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <Stat label="Papers (5 years)" value={p.n_recent} sub={`${fmt(p.n_works)} in total`} />
        <Stat label="h-index" value={p.h_index} sub="within this dataset" />
        <Stat label="Citations" value={fmt(p.citations)} sub={`${fmt(p.citations_recent)} to recent papers`} />
        <Stat label="Early-career mentees" value={p.n_mentees_recent} tone="rose" sub={`${fmt((p.early_career_share || 0) * 100)}% of senior papers`} />
        <Stat label="Pakistan co-authors" value={p.collab_pk_people} tone="amber" sub="distinct, last 5 years" />
        <Stat label="Topic shift" value={p.topic_shift == null ? "–" : `${fmt(p.topic_shift * 100)}%`} sub="change vs. 5 years earlier" />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Publishing activity" sub="CS papers per year in this dataset">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={years}><CartesianGrid vertical={false} stroke="#eee" /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} allowDecimals={false} />
              <Tooltip /><Bar dataKey="works" fill="#0f766e" radius={[3, 3, 0, 0]} /></BarChart>
          </ResponsiveContainer>
        </Section>
        <Section title="Career path" sub="Affiliations by year, from publication metadata">
          <ol className="relative ml-2 border-l border-line">
            {instRuns.map((r, i) => (
              <li key={i} className="mb-3 ml-4">
                <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full border-2 border-white bg-accent" />
                <div className="text-xs text-muted">{r.from === r.to ? r.from : `${r.from}–${r.to}`}</div>
                <Link href={`/institution/${r.inst_id}`} className="text-sm font-medium hover:text-accent">{flag(r.country)} {r.inst_name}</Link>
              </li>
            ))}
          </ol>
          {p.moves?.length > 0 && <div className="mt-2 text-xs text-muted">International moves detected: {p.moves.map((m: any) => `${m.from_country}→${m.to_country} (${m.move_year})`).join(", ")}</div>}
        </Section>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Section title="Co-authorship network" sub="Strongest collaborators and the links between them. Click a node to open that profile.">
          {net ? <ForceGraph data={net} /> : <Spinner />}
        </Section>
        <Section title="Research topics" sub="All time, with the last five years highlighted">
          <ResponsiveContainer width="100%" height={340}>
            <BarChart data={p.topics} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" fontSize={11} hide /><YAxis type="category" dataKey="topic_name" width={170} fontSize={10.5} />
              <Tooltip /><Bar dataKey="n_works" name="all papers" fill="#d6e7e4" radius={[0, 3, 3, 0]} />
              <Bar dataKey="n_recent" name="last 5 years" fill="#0f766e" radius={[0, 3, 3, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Section>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Section title="Recent papers">
          <ul className="divide-y divide-line">
            {p.papers.map((w: any) => (
              <li key={w.work_id} className="flex gap-3 py-2 text-sm">
                <span className="w-10 shrink-0 text-muted">{w.year}</span>
                <div className="min-w-0 flex-1">
                  <a className="hover:text-accent" target="_blank" href={w.doi ? `https://doi.org/${w.doi}` : `https://openalex.org/${w.work_id}`}>{w.title}</a>
                  <div className="text-xs text-muted">{w.topic_name} · {w.position} author · {w.cited_by_count} citations</div>
                </div>
              </li>
            ))}
          </ul>
        </Section>
        <div className="space-y-6">
          <Section title="Frequent co-authors">
            <ul className="space-y-1.5 text-sm">
              {p.coauthors.map((c: any) => (
                <li key={c.author_id} className="flex justify-between gap-2">
                  <Link className="truncate hover:text-accent" href={`/researcher/${c.author_id}`}>{flag(c.country)} {c.name || c.author_id}</Link>
                  <span className="shrink-0 text-xs text-muted">{c.weight} papers · {c.last_year}</span>
                </li>
              ))}
            </ul>
          </Section>
          <Section title="Similar researchers" sub="Nearest neighbours in the embedding index">
            <ul className="space-y-1.5 text-sm">
              {p.similar.map((s: any) => (
                <li key={s.author_id} className="flex justify-between gap-2">
                  <Link className="truncate hover:text-accent" href={`/researcher/${s.author_id}`}>{flag(s.cur_country)} {s.author_name}</Link>
                  <span className="shrink-0 text-xs text-muted">{(s.sim * 100).toFixed(0)}%</span>
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </div>
      {email && <EmailDraft p={p} onClose={() => setEmail(false)} />}
    </div>
  );
}

function runs(rows: any[]) {
  const best = new Map<number, any>();
  rows.forEach((r) => { if (!best.has(r.year) || best.get(r.year).n < r.n) best.set(r.year, r); });
  const ys = [...best.keys()].sort();
  const out: any[] = [];
  ys.forEach((y) => {
    const r = best.get(y);
    const last = out.at(-1);
    if (last && last.inst_id === r.inst_id) last.to = y;
    else out.push({ ...r, from: y, to: y });
  });
  return out.reverse();
}

function EmailDraft({ p, onClose }: { p: any; onClose: () => void }) {
  const [interest, setInterest] = useState("");
  const [name, setName] = useState("");
  const recent = p.papers.slice(0, 2).map((w: any) => `"${w.title}" (${w.year})`).join(" and ");
  const topic = p.top_topics?.[0]?.topic_name || "your research area";
  const body = `Dear Dr. ${p.author_name.split(" ").slice(-1)[0]},

I am ${name || "[your name]"}, a prospective graduate student interested in ${interest || topic}. I recently read your work, including ${recent}, and I was especially interested in [one specific idea from the paper and why it matters to you].

My background: [degree, institution, 1–2 relevant projects or papers, key skills].

I would like to ask whether you expect to take on new students in [term], and whether my interests in ${interest || topic} could fit your group. I have attached my CV and transcript.

Thank you for your time.

Best regards,
${name || "[your name]"}`;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <div className="card max-h-[90vh] w-full max-w-2xl overflow-auto p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between"><h3 className="h-display text-xl font-semibold">Outreach email draft</h3><button onClick={onClose}>✕</button></div>
        <p className="mt-1 text-sm text-muted">A starting point built from their recent papers. Personalise every bracket. Generic emails are usually ignored.</p>
        <div className="mt-4 grid gap-2 md:grid-cols-2">
          <input className="input" placeholder="Your name" value={name} onChange={(e) => setName(e.target.value)} />
          <input className="input" placeholder="Your interest (e.g. multilingual NLP)" value={interest} onChange={(e) => setInterest(e.target.value)} />
        </div>
        <textarea className="input mt-3 h-80 font-mono text-[13px]" value={body} readOnly />
        <div className="mt-3 flex justify-end gap-2">
          <button className="btn-ghost" onClick={() => navigator.clipboard.writeText(body)}>Copy</button>
        </div>
      </div>
    </div>
  );
}
