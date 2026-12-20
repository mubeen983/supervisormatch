"use client";
import { useMemo } from "react";
import { sankey, sankeyLinkHorizontal } from "d3-sankey";
import { countryName, flag } from "@/lib/countries";

export default function Sankey({ links, height = 420 }: { links: { src: string; dst: string; n: number }[]; height?: number }) {
  const W = 860;
  const graph = useMemo(() => {
    if (!links.length) return null;
    const names = [...new Set(links.map((l) => "s:" + l.src)), ...new Set(links.map((l) => "d:" + l.dst))];
    const idx = new Map(names.map((n, i) => [n, i]));
    const g = sankey<any, any>().nodeWidth(12).nodePadding(10).extent([[0, 8], [W, height - 8]])({
      nodes: names.map((name) => ({ name })),
      links: links.map((l) => ({ source: idx.get("s:" + l.src)!, target: idx.get("d:" + l.dst)!, value: l.n })),
    });
    return g;
  }, [links, height]);
  if (!graph) return <p className="text-sm text-muted">No flows for these settings.</p>;
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="w-full">
      {graph.links.map((l: any, i: number) => (
        <path key={i} d={sankeyLinkHorizontal()(l) || ""} fill="none" stroke="#0f766e" strokeOpacity={0.22}
          strokeWidth={Math.max(1, l.width)}>
          <title>{`${l.source.name.slice(2)} → ${countryName(l.target.name.slice(2))}: ${l.value}`}</title>
        </path>
      ))}
      {graph.nodes.map((n: any, i: number) => {
        const isSrc = n.name.startsWith("s:");
        const label = isSrc ? n.name.slice(2) : `${flag(n.name.slice(2))} ${countryName(n.name.slice(2))}`;
        return (
          <g key={i}>
            <rect x={n.x0} y={n.y0} width={n.x1 - n.x0} height={Math.max(1, n.y1 - n.y0)} rx={2} fill={isSrc ? "#17212b" : "#b7791f"} />
            <text x={isSrc ? n.x1 + 6 : n.x0 - 6} y={(n.y0 + n.y1) / 2} dy="0.35em" fontSize={11}
              textAnchor={isSrc ? "start" : "end"} fill="#17212b">
              {label.length > 46 ? label.slice(0, 44) + "…" : label} ({n.value})
            </text>
          </g>
        );
      })}
    </svg>
  );
}
