"use client";
import { useEffect, useState } from "react";

export type SavedResearcher = {
  author_id: string; name: string; institution?: string; country?: string; score?: number;
  n_recent?: number; h_index?: number; n_mentees_recent?: number; topics?: string[]; note?: string; added: string;
};

const KEY = "sm.shortlist.v1";

function read(): SavedResearcher[] {
  if (typeof window === "undefined") return [];
  try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; }
}

export function useShortlist() {
  const [items, setItems] = useState<SavedResearcher[]>([]);
  useEffect(() => {
    setItems(read());
    const on = () => setItems(read());
    window.addEventListener("sm-shortlist", on);
    return () => window.removeEventListener("sm-shortlist", on);
  }, []);
  const save = (next: SavedResearcher[]) => {
    localStorage.setItem(KEY, JSON.stringify(next));
    window.dispatchEvent(new Event("sm-shortlist"));
  };
  return {
    items,
    has: (id: string) => items.some((x) => x.author_id === id),
    toggle: (r: Omit<SavedResearcher, "added">) =>
      save(items.some((x) => x.author_id === r.author_id)
        ? items.filter((x) => x.author_id !== r.author_id)
        : [...items, { ...r, added: new Date().toISOString() }]),
    setNote: (id: string, note: string) => save(items.map((x) => (x.author_id === id ? { ...x, note } : x))),
    remove: (id: string) => save(items.filter((x) => x.author_id !== id)),
  };
}
