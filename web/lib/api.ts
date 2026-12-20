// Snapshot key for a GET path: the same rule is used by scripts/make_snapshot.py.
export const snapshotKey = (path: string) => path.replace(/^\//, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/_+$/, "");

export async function api<T = any>(path: string, body?: unknown): Promise<T> {
  let res: Response | null = null;
  try {
    res = await fetch(`/api${path}`, body === undefined ? { cache: "no-store" } : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    res = null;
  }
  if (res && res.ok) return res.json();
  // Backend unreachable: precomputed GET pages fall back to the snapshot baked into the site.
  if (body === undefined && (!res || res.status >= 500)) {
    const snap = await fetch(`/snapshot/${snapshotKey(path)}.json`).catch(() => null);
    if (snap && snap.ok) return snap.json();
  }
  let msg = res ? res.statusText : "Network error";
  try { if (res) msg = (await res.json()).detail || msg; } catch {}
  throw new Error(msg);
}

export const FEATURE_LABELS: Record<string, { name: string; help: string; color: string }> = {
  fit: { name: "Topic fit", help: "Cosine similarity between your interests and their recent abstracts", color: "#0f766e" },
  A: { name: "Activity", help: "Papers in the last five years (percentile)", color: "#3b82a6" },
  C: { name: "Regional ties", help: "Recent co-authors based in your region (percentile)", color: "#b7791f" },
  E: { name: "Mentorship", help: "Share of their senior-author papers led by early-career first authors", color: "#b4436c" },
  impact: { name: "Impact", help: "h-index within this dataset (percentile)", color: "#6b5ca5" },
  recency: { name: "Recency", help: "Still publishing in the last two years", color: "#7a8793" },
  cites: { name: "You cite them", help: "Your references written by this researcher", color: "#2f855a" },
  network: { name: "Network", help: "Co-authors of your co-authors", color: "#c05621" },
};

export type Result = {
  author_id: string; name: string; institution: string; inst_id: string; country: string; score: number;
  features: Record<string, number>; contributions: Record<string, number>;
  n_recent: number; h_index: number; citations: number; n_mentees_recent: number; early_career_share: number;
  last_year: number; first_year: number; fwci: number | null;
  topics: { topic_name: string; subfield_name: string; n_works: number; n_recent: number }[];
  works_by_year: Record<string, number>; flagged: boolean;
  evidence: { work_id: string; title: string; year: number; doi: string; cited_by_count: number; sim: number }[];
};

export const fmt = (n: number | null | undefined, d = 0) =>
  n === null || n === undefined || Number.isNaN(n) ? "–" : Number(n).toLocaleString("en-US", { maximumFractionDigits: d });
