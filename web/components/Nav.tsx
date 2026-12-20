"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useShortlist } from "@/lib/shortlist";
import SearchBox from "./SearchBox";

const LINKS = [
  ["/match", "Find supervisors"],
  ["/mobility", "Mobility observatory"],
  ["/topics", "Topic trends"],
  ["/analysis", "Analysis"],
  ["/methodology", "Methodology"],
];

export default function Nav() {
  const path = usePathname();
  const { items } = useShortlist();
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-paper/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center gap-6 px-5 py-3">
        <Link href="/" className="flex items-center gap-2">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent text-sm font-bold text-white">SM</span>
          <span className="h-display text-lg font-semibold">SupervisorMatch</span>
        </Link>
        <nav className="hidden items-center gap-1 md:flex">
          {LINKS.map(([href, label]) => (
            <Link key={href} href={href}
              className={`rounded-lg px-3 py-1.5 text-sm ${path?.startsWith(href) ? "bg-accent-soft text-accent font-medium" : "text-muted hover:text-ink"}`}>
              {label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3">
          <div className="hidden w-72 lg:block"><SearchBox compact /></div>
          <Link href="/shortlist" className="btn-ghost !py-1.5">
            ★ Shortlist <span className="rounded-full bg-accent px-1.5 text-[11px] text-white">{items.length}</span>
          </Link>
        </div>
      </div>
    </header>
  );
}
