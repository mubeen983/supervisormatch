"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { flag } from "@/lib/countries";

type Hit = { id: string; name: string; inst?: string; country?: string; n_recent?: number; researchers?: number };

export default function SearchBox({ compact = false, onPick, placeholder }:
  { compact?: boolean; onPick?: (h: Hit) => void; placeholder?: string }) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<{ researchers: Hit[]; institutions: Hit[] }>({ researchers: [], institutions: [] });
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (q.trim().length < 2) { setRes({ researchers: [], institutions: [] }); return; }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then(setRes).catch(() => {}), 180);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  const pick = (h: Hit, kind: "r" | "i") => {
    setOpen(false); setQ("");
    if (onPick && kind === "r") return onPick(h);
    router.push(kind === "r" ? `/researcher/${h.id}` : `/institution/${h.id}`);
  };
  const any = res.researchers.length + res.institutions.length > 0;

  return (
    <div ref={box} className="relative">
      <input className={`input ${compact ? "!py-1.5" : "!py-3 text-base"}`} value={q} onFocus={() => setOpen(true)}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        placeholder={placeholder || "Search researchers or institutions…"} />
      {open && any && (
        <div className="absolute z-50 mt-1 w-full min-w-80 overflow-hidden rounded-xl border border-line bg-white shadow-xl">
          {res.researchers.length > 0 && <div className="label px-3 pt-2">Researchers</div>}
          {res.researchers.map((h) => (
            <button key={h.id} onClick={() => pick(h, "r")} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper">
              <span>{flag(h.country)}</span>
              <span className="font-medium">{h.name}</span>
              <span className="truncate text-xs text-muted">{h.inst}</span>
            </button>
          ))}
          {!onPick && res.institutions.length > 0 && <div className="label px-3 pt-2">Institutions</div>}
          {!onPick && res.institutions.map((h) => (
            <button key={h.id} onClick={() => pick(h, "i")} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-paper">
              <span>{flag(h.country)}</span><span>{h.name}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
