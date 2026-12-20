"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, FEATURE_LABELS, fmt, Result } from "@/lib/api";
import { countryName, flag } from "@/lib/countries";
import { useShortlist } from "@/lib/shortlist";
import SearchBox from "@/components/SearchBox";
import { ErrorBox, ScoreBar, Sparkline, Spinner, Tabs, Toggle } from "@/components/ui";

const PRESETS: [string, string, string][] = [
  ["balanced", "Balanced", "Fit first, then activity, mentorship and your network"],
  ["topic", "Pure topic fit", "Only semantic similarity"],
  ["mentorship", "Mentorship-focused", "Favour people who supervise early-career researchers"],
  ["pakistan", "Pakistan-friendly", "Favour people who already work with Pakistan-based researchers"],
  ["established", "Established labs", "Favour high-impact researchers"],
];
const REGIONS = ["PK", "South Asia"];
const YEARS = [2021, 2022, 2023, 2024, 2025, 2026];

export default function MatchPage() {
  const [text, setText] = useState("");
  const [me, setMe] = useState<{ id: string; name: string } | null>(null);
  const [preset, setPreset] = useState("balanced");
  const [weights, setWeights] = useState<Record<string, number> | null>(null);
  const [presets, setPresets] = useState<Record<string, Record<string, number>>>({});
  const [countries, setCountries] = useState<{ code: string; candidates: number }[]>([]);
  const [only, setOnly] = useState<string[]>([]);
  const [excl, setExcl] = useState<string[]>(["PK"]);
  const [region, setRegion] = useState("PK");
  const [minRecent, setMinRecent] = useState(2);
  const [mentor, setMentor] = useState(false);
  const [view, setView] = useState("people");
  const [res, setRes] = useState<Result[] | null>(null);
  const [labs, setLabs] = useState<any[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [compare, setCompare] = useState<string[]>([]);
  const sl = useShortlist();

  useEffect(() => {
    api("/presets").then(setPresets).catch(() => {});
    api("/meta/countries").then(setCountries).catch(() => {});
    const q = sessionStorage.getItem("sm.query") || new URLSearchParams(window.location.search).get("q");
    if (q) { setText(q); sessionStorage.removeItem("sm.query"); setTimeout(() => run(q), 50); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const w = weights || presets[preset] || {};
  const body = (t = text) => ({ text: t, author: me?.id, countries: only, exclude_countries: excl, region, preset,
    weights: weights || undefined, min_recent: minRecent, early_career_friendly: mentor, k: 30 });

  async function run(t = text) {
    if (!t.trim() && !me) return;
    setBusy(true); setErr("");
    try {
      const [m, l] = await Promise.all([api("/match", body(t)), api("/labs", body(t))]);
      setRes(m.results); setLabs(l.labs);
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }

  const exportCsv = () => {
    if (!res) return;
    const head = ["rank", "name", "institution", "country", "score", "topic_fit", "recent_papers", "h_index", "mentees", "openalex"];
    const rows = res.map((r, i) => [i + 1, r.name, r.institution, r.country, r.score.toFixed(3), r.features.fit.toFixed(3),
      r.n_recent, r.h_index, r.n_mentees_recent, `https://openalex.org/${r.author_id}`]);
    const csv = [head, ...rows].map((r) => r.map((x) => `"${String(x ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "supervisormatch-results.csv"; a.click();
  };

  const compared = useMemo(() => (res || []).filter((r) => compare.includes(r.author_id)), [res, compare]);

  return (
    <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
      {/* ---------------- controls ---------------- */}
      {/* Sticky, but capped at the viewport height with its own scroll, so every filter stays reachable
          however long the results list is. */}
      <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto lg:overscroll-contain lg:pb-4 lg:pr-1">
        <div className="card p-4">
          <div className="label mb-2">Your research interests</div>
          <textarea className="input min-h-36" value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Describe your interests, or paste your statement of purpose or abstracts you like…" />
          <div className="label mb-1.5 mt-3">…and/or use your own papers</div>
          {me ? (
            <div className="flex items-center justify-between rounded-xl bg-accent-soft px-3 py-2 text-sm">
              <span>Using papers by <b>{me.name}</b></span>
              <button className="text-xs text-muted hover:text-rose" onClick={() => setMe(null)}>remove</button>
            </div>
          ) : (
            <SearchBox compact placeholder="Find yourself by name (if you have papers)" onPick={(h) => setMe({ id: h.id, name: h.name })} />
          )}
          <p className="mt-1.5 text-[11px] text-muted">With your profile, the ranking adds your co-author network and excludes people you have already worked with.</p>
          <button className="btn-primary mt-4 w-full justify-center" disabled={busy} onClick={() => run()}>
            {busy ? "Ranking…" : "Find supervisors"}
          </button>
        </div>

        <div className="card space-y-4 p-4">
          <div>
            <div className="label mb-2">Ranking style</div>
            <div className="space-y-1">
              {PRESETS.map(([k, name, help]) => (
                <button key={k} onClick={() => { setPreset(k); setWeights(null); }}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${preset === k && !weights ? "border-accent bg-accent-soft" : "border-line hover:border-accent/50"}`}>
                  <div className="font-medium">{name}</div><div className="text-[11px] text-muted">{help}</div>
                </button>
              ))}
            </div>
          </div>
          <details>
            <summary className="cursor-pointer text-sm font-medium">Fine-tune weights {weights && <span className="chip ml-1">custom</span>}</summary>
            <div className="mt-3 space-y-2.5">
              {Object.keys(FEATURE_LABELS).map((k) => (
                <div key={k}>
                  <div className="flex justify-between text-xs"><span title={FEATURE_LABELS[k].help}>{FEATURE_LABELS[k].name}</span><span className="text-muted">{(w[k] ?? 0).toFixed(2)}</span></div>
                  <input type="range" min={0} max={k === "fit" ? 2 : 1} step={0.05} value={w[k] ?? 0} className="w-full"
                    onChange={(e) => setWeights({ ...w, [k]: Number(e.target.value) })} />
                </div>
              ))}
            </div>
          </details>
        </div>

        <div className="card space-y-3 p-4">
          <div className="label">Filters</div>
          <CountryPicker label="Only these countries" all={countries} value={only} onChange={setOnly} />
          <CountryPicker label="Exclude countries" all={countries} value={excl} onChange={setExcl} />
          <div>
            <div className="mb-1 flex justify-between text-xs"><span>Min. papers in last 5 years</span><span className="text-muted">{minRecent}</span></div>
            <input type="range" min={1} max={20} value={minRecent} onChange={(e) => setMinRecent(Number(e.target.value))} className="w-full" />
          </div>
          <div>
            <div className="mb-1 text-xs">Region for &ldquo;regional ties&rdquo;</div>
            <select className="input" value={region} onChange={(e) => setRegion(e.target.value)}>
              {REGIONS.map((r) => <option key={r} value={r}>{r === "PK" ? "Pakistan" : r}</option>)}
            </select>
          </div>
          <Toggle checked={mentor} onChange={setMentor} label="Only people with early-career mentees" />
          <button className="btn-ghost w-full justify-center" onClick={() => run()}>Apply</button>
        </div>
      </aside>

      {/* ---------------- results ---------------- */}
      <section className="min-w-0">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="h-display text-3xl font-semibold">Supervisor matches</h1>
            <p className="text-sm text-muted">Ranked by research fit and recent activity, not by who has openings.</p>
          </div>
          <div className="flex items-center gap-2">
            <Tabs value={view} onChange={setView} tabs={[["people", `People${res ? ` (${res.length})` : ""}`], ["labs", `Labs${labs ? ` (${labs.length})` : ""}`]]} />
            {res && <button className="btn-ghost" onClick={exportCsv}>Export CSV</button>}
          </div>
        </div>

        {err && <ErrorBox error={err} />}
        {busy && <Spinner label="Embedding your query and searching the index" />}
        {!busy && !res && !err && (
          <div className="card grid place-items-center p-16 text-center text-muted">
            <div className="h-display text-2xl text-ink">Describe your interests to begin</div>
            <p className="mt-2 max-w-md text-sm">Your text is embedded with the same model as every paper, compared against
              recency-weighted researcher profiles through a FAISS index, then re-ranked with activity, mentorship, regional and network signals.</p>
          </div>
        )}

        {compared.length >= 2 && <Compare rows={compared} onClear={() => setCompare([])} />}

        {!busy && view === "people" && res && (
          <div className="space-y-3">
            {res.length === 0 && <div className="card p-8 text-center text-muted">No researchers match. Loosen the filters.</div>}
            {res.map((r, i) => (
              <article key={r.author_id} className="card fade-in p-5">
                <div className="flex flex-wrap items-start gap-4">
                  <div className="h-display w-8 text-2xl text-muted">{i + 1}</div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={`/researcher/${r.author_id}`} className="h-display text-xl font-semibold hover:text-accent">{r.name}</Link>
                      {r.flagged && <span className="chip !border-rose/40 !text-rose" title="Possible merged profile">check profile</span>}
                    </div>
                    <div className="text-sm text-muted">
                      {flag(r.country)} {r.inst_id ? <Link className="hover:text-accent" href={`/institution/${r.inst_id}`}>{r.institution}</Link> : r.institution || "Unknown institution"} · {countryName(r.country)}
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {r.topics.slice(0, 4).map((t) => <span key={t.topic_name} className="chip">{t.topic_name}</span>)}
                    </div>
                  </div>
                  <div className="w-44 text-right">
                    <div className="label">Match score</div>
                    <div className="h-display text-3xl font-semibold text-accent">{r.score.toFixed(2)}</div>
                    <div className="text-xs text-muted">topic fit {(r.features.fit * 100).toFixed(0)}%</div>
                  </div>
                </div>

                <div className="mt-4 grid gap-4 md:grid-cols-[1fr_auto]">
                  <ScoreBar contributions={r.contributions} total={r.score} />
                  <div className="flex items-end gap-5 text-center text-xs text-muted">
                    <div><div className="text-base font-semibold text-ink">{r.n_recent}</div>papers (5y)</div>
                    <div><div className="text-base font-semibold text-ink">{r.n_mentees_recent}</div>mentees</div>
                    <div><div className="text-base font-semibold text-ink">{r.h_index}</div>h-index</div>
                    <div><Sparkline data={r.works_by_year} years={YEARS} width={90} height={26} /><div>{YEARS[0]}–{YEARS.at(-1)}</div></div>
                  </div>
                </div>

                {r.evidence.length > 0 && (
                  <div className="mt-4 rounded-xl bg-paper p-3">
                    <div className="label mb-1.5">Why: their papers closest to your interests</div>
                    <ul className="space-y-1 text-sm">
                      {r.evidence.map((p) => (
                        <li key={p.work_id} className="flex gap-2">
                          <span className="w-10 shrink-0 text-xs text-accent">{(p.sim * 100).toFixed(0)}%</span>
                          <a className="hover:text-accent" target="_blank" href={p.doi ? `https://doi.org/${p.doi}` : `https://openalex.org/${p.work_id}`}>
                            {p.title}</a>
                          <span className="shrink-0 text-xs text-muted">{p.year}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  <button className={sl.has(r.author_id) ? "btn-primary !py-1.5" : "btn-ghost !py-1.5"}
                    onClick={() => sl.toggle({ author_id: r.author_id, name: r.name, institution: r.institution, country: r.country,
                      score: r.score, n_recent: r.n_recent, h_index: r.h_index, n_mentees_recent: r.n_mentees_recent,
                      topics: r.topics.slice(0, 3).map((t) => t.topic_name) })}>
                    {sl.has(r.author_id) ? "★ Shortlisted" : "☆ Shortlist"}
                  </button>
                  <label className="btn-ghost !py-1.5 cursor-pointer">
                    <input type="checkbox" checked={compare.includes(r.author_id)}
                      onChange={(e) => setCompare(e.target.checked ? [...compare, r.author_id].slice(-4) : compare.filter((x) => x !== r.author_id))} />
                    Compare
                  </label>
                  <Link href={`/researcher/${r.author_id}`} className="btn-ghost !py-1.5">Profile & network</Link>
                  <a className="btn-ghost !py-1.5" target="_blank" href={`https://openalex.org/${r.author_id}`}>OpenAlex ↗</a>
                </div>
              </article>
            ))}
          </div>
        )}

        {!busy && view === "labs" && labs && (
          <div className="grid gap-3 md:grid-cols-2">
            {labs.map((l, i) => (
              <article key={l.inst_id} className="card p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="label">#{i + 1} · {countryName(l.country)}</div>
                    <Link href={`/institution/${l.inst_id}`} className="h-display text-lg font-semibold hover:text-accent">{flag(l.country)} {l.institution}</Link>
                  </div>
                  <div className="text-right"><div className="h-display text-2xl text-accent">{l.score.toFixed(2)}</div><div className="text-[11px] text-muted">group score</div></div>
                </div>
                <div className="mt-2 text-xs text-muted">{l.matching} matching researchers · {l.recent_works} recent papers · {l.mentees} early-career mentees</div>
                <ul className="mt-3 space-y-1 text-sm">
                  {l.people.map((p: any) => (
                    <li key={p.author_id} className="flex justify-between"><Link className="hover:text-accent" href={`/researcher/${p.author_id}`}>{p.name}</Link><span className="text-muted">{p.score.toFixed(2)}</span></li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function CountryPicker({ label, all, value, onChange }: { label: string; all: { code: string; candidates: number }[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div>
      <div className="mb-1 text-xs">{label}</div>
      <div className="mb-1.5 flex flex-wrap gap-1">
        {value.map((c) => (
          <button key={c} className="chip !border-accent/40 !text-accent" onClick={() => onChange(value.filter((x) => x !== c))}>
            {flag(c)} {c} ×
          </button>
        ))}
      </div>
      <select className="input" value="" onChange={(e) => e.target.value && onChange([...new Set([...value, e.target.value])])}>
        <option value="">Add a country…</option>
        {all.map((c) => <option key={c.code} value={c.code}>{countryName(c.code)} ({c.candidates})</option>)}
      </select>
    </div>
  );
}

function Compare({ rows, onClear }: { rows: Result[]; onClear: () => void }) {
  const metrics: [string, (r: Result) => React.ReactNode][] = [
    ["Institution", (r) => `${flag(r.country)} ${r.institution || "–"}`],
    ["Match score", (r) => r.score.toFixed(2)],
    ...Object.keys(FEATURE_LABELS).map((k) => [FEATURE_LABELS[k].name, (r: Result) => (r.features[k] * 100).toFixed(0) + "%"] as [string, (r: Result) => React.ReactNode]),
    ["Papers (5y)", (r) => r.n_recent],
    ["Early-career mentees", (r) => r.n_mentees_recent],
    ["h-index", (r) => r.h_index],
    ["Active since", (r) => r.first_year],
    ["Main topics", (r) => r.topics.slice(0, 2).map((t) => t.topic_name).join(", ")],
  ];
  return (
    <div className="card mb-4 overflow-x-auto p-4">
      <div className="mb-2 flex justify-between"><div className="h-display text-lg font-semibold">Side-by-side comparison</div><button className="text-xs text-muted" onClick={onClear}>clear</button></div>
      <table className="w-full text-sm">
        <thead><tr><th></th>{rows.map((r) => <th key={r.author_id} className="p-2 text-left font-semibold">{r.name}</th>)}</tr></thead>
        <tbody>
          {metrics.map(([m, f]) => (
            <tr key={m} className="border-t border-line"><td className="p-2 text-muted">{m}</td>{rows.map((r) => <td key={r.author_id} className="p-2">{f(r)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
