"use client";
import { useMemo, useState } from "react";
import { geoEqualEarth, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import world from "world-atlas/countries-110m.json";
import { countryName, toNumeric } from "@/lib/countries";

const W = 900, H = 440;

export default function WorldMap({ values, highlight, label = "researchers", onPick }:
  { values: { country: string; n: number }[]; highlight?: string; label?: string; onPick?: (code: string) => void }) {
  const [hover, setHover] = useState<{ name: string; n: number; x: number; y: number } | null>(null);
  const { features, path } = useMemo(() => {
    const fc: any = feature(world as any, (world as any).objects.countries);
    const proj = geoEqualEarth().fitSize([W, H], fc);
    return { features: fc.features, path: geoPath(proj) };
  }, []);
  const byNum = useMemo(() => {
    const m = new Map<string, { code: string; n: number }>();
    values.forEach((v) => { const num = toNumeric(v.country); if (num) m.set(String(Number(num)), { code: v.country, n: v.n }); });
    return m;
  }, [values]);
  const max = Math.max(1, ...values.map((v) => v.n));
  const hl = highlight ? String(Number(toNumeric(highlight))) : null;
  const color = (n: number) => {
    const t = Math.sqrt(n / max);
    return `rgba(15,118,110,${0.12 + 0.88 * t})`;
  };
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        {features.map((f: any) => {
          const id = String(Number(f.id));
          const v = byNum.get(id);
          const isHl = id === hl;
          return (
            <path key={f.id + (f.properties?.name || "")} d={path(f) || ""}
              fill={isHl ? "#b7791f" : v ? color(v.n) : "#ebe9e2"} stroke="#fff" strokeWidth={0.5}
              className={v || isHl ? "cursor-pointer" : ""}
              onMouseMove={(e) => {
                const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
                setHover({ name: v ? countryName(v.code) : f.properties?.name, n: v?.n || 0, x: e.clientX - r.left, y: e.clientY - r.top });
              }}
              onMouseLeave={() => setHover(null)}
              onClick={() => v && onPick?.(v.code)} />
          );
        })}
      </svg>
      {hover && (
        <div className="pointer-events-none absolute rounded-lg bg-ink px-2.5 py-1.5 text-xs text-white shadow"
          style={{ left: hover.x + 12, top: hover.y + 12 }}>
          <b>{hover.name}</b> · {hover.n.toLocaleString()} {label}
        </div>
      )}
      <div className="mt-2 flex items-center gap-2 text-[11px] text-muted">
        <span>fewer</span>
        <span className="h-2 w-32 rounded-full" style={{ background: "linear-gradient(90deg, rgba(15,118,110,.12), rgba(15,118,110,1))" }} />
        <span>more {label}</span>
        {highlight && <><span className="ml-3 h-2 w-3 rounded-sm bg-amber" /> {countryName(highlight)}</>}
      </div>
    </div>
  );
}
