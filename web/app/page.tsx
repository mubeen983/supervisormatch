"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, fmt } from "@/lib/api";

const EXAMPLES = [
  "Low-resource NLP and machine translation for Urdu and other South Asian languages",
  "Federated learning with privacy guarantees for medical imaging",
  "Intrusion detection for IoT networks using deep learning",
  "Reinforcement learning for robot manipulation",
];

export default function Home() {
  const [s, setS] = useState<any>(null);
  const [text, setText] = useState("");
  const router = useRouter();
  useEffect(() => { api("/stats").then(setS).catch(() => {}); }, []);
  const go = (t: string) => { sessionStorage.setItem("sm.query", t); router.push("/match"); };

  return (
    <div className="fade-in">
      <section className="grid gap-10 py-10 lg:grid-cols-[1.25fr_1fr] lg:items-center">
        <div>
          <span className="chip !border-accent/30 !bg-accent-soft !text-accent">Built on the OpenAlex research graph</span>
          <h1 className="h-display mt-4 text-5xl font-semibold leading-[1.05] md:text-6xl">
            Find the supervisor whose <em className="text-accent">current</em> research fits yours.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-muted">
            Describe what you want to work on. SupervisorMatch ranks researchers and labs by how closely their recent
            papers match, how active they are, whether they supervise early-career researchers, and whether they already
            collaborate with your region.
          </p>
          <div className="mt-7 card p-2 shadow-sm">
            <textarea className="w-full resize-none rounded-xl p-3 text-base outline-none" rows={3} value={text}
              onChange={(e) => setText(e.target.value)} placeholder="e.g. Explainable AI for medical diagnosis, graph neural networks…" />
            <div className="flex items-center justify-between px-2 pb-1">
              <span className="text-xs text-muted">Or paste your statement of purpose or an abstract you like</span>
              <button className="btn-primary" onClick={() => go(text || EXAMPLES[0])}>Find supervisors →</button>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((e) => <button key={e} onClick={() => go(e)} className="chip hover:border-accent hover:text-accent">{e}</button>)}
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          {[
            ["Works scanned from the snapshot", s?.bronze ? fmt(s.bronze.rows_scanned) : "…", "streamed from S3 with column pruning"],
            ["Computer science works", s ? fmt(s.works) : "…", `${s ? fmt(s.in_scope_works) : "…"} embedded (2015+, English)`],
            ["Researchers profiled", s ? fmt(s.researchers) : "…", `${s ? fmt(s.candidates) : "…"} rankable supervisors`],
            ["Institutions · countries", s ? `${fmt(s.institutions)} · ${s.countries}` : "…", "affiliations over time"],
          ].map(([l, v, sub]) => (
            <div key={l} className="card p-5">
              <div className="label">{l}</div>
              <div className="h-display mt-2 text-3xl font-semibold">{v}</div>
              <div className="mt-1 text-xs text-muted">{sub}</div>
            </div>
          ))}
          <div className="col-span-2 rounded-2xl bg-ink p-5 text-sm text-white/85">
            <div className="label !text-white/60">Pinned snapshot</div>
            OpenAlex {s?.snapshot?.snapshot_date || "…"}: {s?.snapshot ? fmt(s.snapshot.total_records) : "…"} works in{" "}
            {s?.snapshot?.total_files || "…"} files ({s?.snapshot ? fmt(s.snapshot.total_bytes / 1e9) : "…"} GB). This build
            processed {s?.bronze?.files || "…"} files in a pinned random order through a Spark + Delta Lake lakehouse.
          </div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {[
          ["/match", "Match supervisors and labs", "Semantic matching over researcher profiles, with transparent score breakdowns, the papers behind each match, filters and adjustable weights."],
          ["/mobility", "Pakistan mobility observatory", "Where do Pakistan-affiliated researchers move, from which universities, at what career stage, and who returns? Every country can be explored."],
          ["/topics", "Topic trends", "Fastest-growing CS research topics worldwide and in Pakistan, to help you pick a direction with momentum."],
        ].map(([href, t, d]) => (
          <Link key={href} href={href} className="card group p-6 transition hover:border-accent">
            <h3 className="h-display text-xl font-semibold group-hover:text-accent">{t} →</h3>
            <p className="mt-2 text-sm text-muted">{d}</p>
          </Link>
        ))}
      </section>

      <section className="mt-10 grid gap-6 rounded-2xl border border-amber/30 bg-amber-soft p-6 md:grid-cols-[auto_1fr]">
        <div className="text-3xl">⚖️</div>
        <div className="text-sm">
          <b>What this tool can and can&apos;t tell you.</b> Scores reflect topic alignment and recent publishing momentum
          from public bibliographic metadata. They are not judgements of a scholar&apos;s quality, and they cannot show whether
          a professor has funding or open positions. OpenAlex author profiles are built algorithmically, so some profiles merge
          or split people; flagged profiles are marked. <Link href="/methodology" className="link">Read the methodology</Link>.
        </div>
      </section>
    </div>
  );
}
