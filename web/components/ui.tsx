"use client";
import { FEATURE_LABELS } from "@/lib/api";

export function Stat({ label, value, sub, tone = "ink" }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: string }) {
  return (
    <div className="card p-4">
      <div className="label">{label}</div>
      <div className={`h-display mt-1 text-3xl font-semibold ${tone === "accent" ? "text-accent" : tone === "rose" ? "text-rose" : tone === "amber" ? "text-amber" : ""}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  );
}

export function Section({ title, sub, right, children, className = "" }:
  { title: React.ReactNode; sub?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`card p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h3 className="h-display text-lg font-semibold">{title}</h3>
          {sub && <p className="mt-0.5 text-sm text-muted">{sub}</p>}
        </div>
        {right}
      </div>
      {children}
    </section>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-accent border-t-transparent" />{label}…
    </div>
  );
}

export function ErrorBox({ error }: { error: string }) {
  return <div className="rounded-xl border border-rose/30 bg-rose/5 p-4 text-sm text-rose">{error}</div>;
}

export function Sparkline({ data, years, width = 120, height = 30 }: { data: Record<string, number>; years: number[]; width?: number; height?: number }) {
  const vals = years.map((y) => data?.[y] ?? data?.[String(y)] ?? 0);
  const max = Math.max(1, ...vals);
  const bw = width / vals.length;
  return (
    <svg width={width} height={height} className="overflow-visible">
      {vals.map((v, i) => (
        <g key={i}>
          <rect x={i * bw + 1} y={height - (v / max) * height} width={bw - 2} height={(v / max) * height} rx={1.5}
            className="fill-accent/70" />
          <title>{`${years[i]}: ${v} papers`}</title>
        </g>
      ))}
    </svg>
  );
}

export function ScoreBar({ contributions, total }: { contributions: Record<string, number>; total: number }) {
  const entries = Object.entries(contributions).filter(([, v]) => v > 0.0005);
  const sum = entries.reduce((s, [, v]) => s + v, 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-line">
        {entries.map(([k, v]) => (
          <div key={k} style={{ width: `${(v / sum) * 100}%`, background: FEATURE_LABELS[k]?.color }}
            title={`${FEATURE_LABELS[k]?.name}: +${v.toFixed(3)}`} />
        ))}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-muted">
        {entries.sort((a, b) => b[1] - a[1]).map(([k, v]) => (
          <span key={k} className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full" style={{ background: FEATURE_LABELS[k]?.color }} />
            {FEATURE_LABELS[k]?.name} {((v / total) * 100).toFixed(0)}%
          </span>
        ))}
      </div>
    </div>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: [string, string][]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="inline-flex rounded-xl border border-line bg-white p-1">
      {tabs.map(([k, label]) => (
        <button key={k} onClick={() => onChange(k)}
          className={`rounded-lg px-3 py-1.5 text-sm ${value === k ? "bg-accent text-white" : "text-muted hover:text-ink"}`}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm">
      <span className={`relative h-5 w-9 rounded-full transition ${checked ? "bg-accent" : "bg-line"}`} onClick={() => onChange(!checked)}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition ${checked ? "left-4.5" : "left-0.5"}`} />
      </span>
      {label}
    </label>
  );
}
