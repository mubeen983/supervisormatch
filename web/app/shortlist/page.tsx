"use client";
import Link from "next/link";
import { countryName, flag } from "@/lib/countries";
import { useShortlist } from "@/lib/shortlist";

const STATUSES = ["To research", "Emailed", "Replied", "Interview", "Not a fit"];

export default function Shortlist() {
  const { items, remove, setNote } = useShortlist();
  const exportCsv = () => {
    const head = ["name", "institution", "country", "score", "recent_papers", "h_index", "mentees", "topics", "note", "openalex"];
    const rows = items.map((r) => [r.name, r.institution, r.country, r.score?.toFixed(3) ?? "", r.n_recent ?? "", r.h_index ?? "",
      r.n_mentees_recent ?? "", (r.topics || []).join("; "), r.note || "", `https://openalex.org/${r.author_id}`]);
    const csv = [head, ...rows].map((r) => r.map((x) => `"${String(x).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "my-supervisor-shortlist.csv"; a.click();
  };
  return (
    <div className="fade-in space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="label">Your shortlist</div>
          <h1 className="h-display mt-1 text-4xl font-semibold">Supervisors you&apos;re considering</h1>
          <p className="text-muted">Saved in this browser only. Track your outreach and export it to a spreadsheet.</p>
        </div>
        {items.length > 0 && <button className="btn-primary" onClick={exportCsv}>Export CSV</button>}
      </header>
      {items.length === 0 ? (
        <div className="card p-14 text-center text-muted">Nothing saved yet. <Link href="/match" className="link">Find supervisors</Link> and press ☆ to save them.</div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted"><tr className="[&>th]:p-3"><th>Researcher</th><th>Topics</th><th className="text-right">Papers (5y)</th><th className="text-right">Mentees</th><th className="text-right">h</th><th>Status / notes</th><th></th></tr></thead>
            <tbody>{items.map((r) => {
              const [status, ...rest] = (r.note || "To research|").split("|");
              return (
                <tr key={r.author_id} className="border-t border-line align-top [&>td]:p-3">
                  <td><Link href={`/researcher/${r.author_id}`} className="font-medium hover:text-accent">{r.name}</Link>
                    <div className="text-xs text-muted">{flag(r.country)} {r.institution} · {countryName(r.country)}</div></td>
                  <td className="max-w-64 text-xs text-muted">{(r.topics || []).join(", ")}</td>
                  <td className="text-right">{r.n_recent ?? "–"}</td><td className="text-right">{r.n_mentees_recent ?? "–"}</td><td className="text-right">{r.h_index ?? "–"}</td>
                  <td className="w-72">
                    <select className="input mb-1 !py-1" value={status} onChange={(e) => setNote(r.author_id, `${e.target.value}|${rest.join("|")}`)}>
                      {STATUSES.map((s) => <option key={s}>{s}</option>)}
                    </select>
                    <input className="input !py-1" placeholder="Notes" value={rest.join("|")} onChange={(e) => setNote(r.author_id, `${status}|${e.target.value}`)} />
                  </td>
                  <td><button className="text-xs text-muted hover:text-rose" onClick={() => remove(r.author_id)}>remove</button></td>
                </tr>);
            })}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
