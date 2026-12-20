"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation } from "d3-force";
import { countryName } from "@/lib/countries";

const PALETTE = ["#0f766e", "#b7791f", "#3b82a6", "#b4436c", "#6b5ca5", "#2f855a", "#c05621", "#7a8793"];

export default function ForceGraph({ data, height = 420 }: { data: { nodes: any[]; links: any[]; center: string }; height?: number }) {
  const W = 760;
  const router = useRouter();
  const [state, setState] = useState<{ nodes: any[]; links: any[] } | null>(null);
  const [hover, setHover] = useState<any>(null);
  useEffect(() => {
    const nodes = data.nodes.map((n) => ({ ...n }));
    const ids = new Set(nodes.map((n) => n.id));
    const links = data.links.filter((l) => ids.has(l.source) && ids.has(l.target)).map((l) => ({ ...l }));
    const sim = forceSimulation(nodes as any)
      .force("link", forceLink(links as any).id((d: any) => d.id).distance(70).strength(0.4))
      .force("charge", forceManyBody().strength(-160))
      .force("center", forceCenter(W / 2, height / 2))
      .force("collide", forceCollide(14))
      .stop();
    for (let i = 0; i < 260; i++) sim.tick();
    nodes.forEach((n: any) => { n.x = Math.max(16, Math.min(W - 16, n.x)); n.y = Math.max(16, Math.min(height - 16, n.y)); });
    setState({ nodes, links });
  }, [data, height]);
  if (!state) return null;
  const countries = [...new Set(state.nodes.map((n) => n.country || "?"))];
  const col = (c: string) => PALETTE[countries.indexOf(c || "?") % PALETTE.length];
  const maxW = Math.max(1, ...state.links.map((l) => l.weight));
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${height}`} className="w-full rounded-xl bg-paper/60">
        {state.links.map((l: any, i) => (
          <line key={i} x1={l.source.x} y1={l.source.y} x2={l.target.x} y2={l.target.y} stroke="#9aa5b1"
            strokeOpacity={0.35 + 0.5 * (l.weight / maxW)} strokeWidth={0.6 + 2.4 * (l.weight / maxW)} />
        ))}
        {state.nodes.map((n: any) => {
          const c = n.id === data.center;
          const r = c ? 11 : 4 + Math.min(7, Math.sqrt(n.n_recent || 1));
          return (
            <g key={n.id} transform={`translate(${n.x},${n.y})`} className="cursor-pointer"
              onMouseEnter={() => setHover(n)} onMouseLeave={() => setHover(null)}
              onClick={() => router.push(`/researcher/${n.id}`)}>
              <circle r={r} fill={col(n.country)} stroke={c ? "#17212b" : "#fff"} strokeWidth={c ? 2.5 : 1.2} />
              {(c || (n.n_recent || 0) > 15) && (
                <text y={-r - 4} textAnchor="middle" fontSize={10} fill="#17212b">{(n.name || "").split(" ").slice(-1)[0]}</text>
              )}
            </g>
          );
        })}
      </svg>
      {hover && (
        <div className="pointer-events-none absolute left-3 top-3 rounded-lg bg-ink px-3 py-2 text-xs text-white shadow">
          <b>{hover.name}</b><br />{hover.institution} · {countryName(hover.country)}<br />{hover.n_recent} recent papers · h={hover.h_index}
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-muted">
        {countries.slice(0, 8).map((c) => (
          <span key={c} className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: col(c) }} />{countryName(c)}</span>
        ))}
      </div>
    </div>
  );
}
