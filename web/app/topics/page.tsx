"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "@/lib/api";
import { Section, Spinner, Tabs } from "@/components/ui";

const COLORS = ["#0f766e", "#b7791f", "#b4436c", "#3b82a6", "#6b5ca5", "#2f855a"];

export default function Topics() {
  const [scope, setScope] = useState("global");
  const [d, setD] = useState<any>(null);
  const router = useRouter();
  useEffect(() => { setD(null); api(`/topics/trends?scope=${scope}`).then(setD); }, [scope]);
  const series = (() => {
    if (!d) return [];
    const by: Record<number, any> = {};
    d.series.forEach((r: any) => { (by[r.year] ||= { year: r.year })[r.topic_name] = r.n; });
    return Object.values(by).sort((a: any, b: any) => a.year - b.year);
  })();
  const names = d ? d.rising.slice(0, 6).map((r: any) => r.topic_name) : [];
  const search = (t: string) => { sessionStorage.setItem("sm.query", t); router.push("/match"); };
  return (
    <div className="fade-in space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="label">Topic trends</div>
          <h1 className="h-display mt-1 text-4xl font-semibold">Which CS topics are gaining momentum?</h1>
          <p className="mt-1 text-muted">Growth = papers in 2023–25 against 2020–22, counting only steady growth: at least 10 recent and 5 earlier papers, no single year holding most of the growth (filters out OpenAlex topic re-labelling artifacts).</p>
        </div>
        <Tabs value={scope} onChange={setScope} tabs={[["global", "Worldwide"], ["pk", "Pakistan-affiliated"]]} />
      </header>
      {!d ? <Spinner /> : (
        <>
          <Section title="Trajectories of the fastest-rising topics">
            <ResponsiveContainer width="100%" height={320}>
              <LineChart data={series}><CartesianGrid vertical={false} stroke="#eee" /><XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
                {names.map((n: string, i: number) => <Line key={n} dataKey={n} stroke={COLORS[i]} strokeWidth={2} dot={false} />)}
              </LineChart>
            </ResponsiveContainer>
          </Section>
          <Section title="Rising topics" sub="Click a topic to find supervisors working on it">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted"><tr><th className="py-1">Topic</th><th>Subfield</th><th className="text-right">2020–22</th><th className="text-right">2023–25</th><th className="text-right">Growth</th></tr></thead>
              <tbody>{d.rising.map((r: any) => (
                <tr key={r.topic_name} className="cursor-pointer border-t border-line hover:bg-paper" onClick={() => search(r.topic_name)}>
                  <td className="py-1.5 font-medium">{r.topic_name}</td><td className="text-xs text-muted">{r.subfield}</td>
                  <td className="text-right">{fmt(r.prior)}</td><td className="text-right">{fmt(r.recent)}</td>
                  <td className="text-right font-semibold text-accent">×{fmt(r.growth, 1)}</td>
                </tr>))}</tbody>
            </table>
          </Section>
        </>
      )}
    </div>
  );
}
