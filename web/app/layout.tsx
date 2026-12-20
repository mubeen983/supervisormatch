import type { Metadata } from "next";
import { Fraunces, Inter } from "next/font/google";
import Nav from "@/components/Nav";
import "./globals.css";

const fraunces = Fraunces({ subsets: ["latin"], variable: "--font-fraunces", display: "swap" });
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: "SupervisorMatch: find your research supervisor",
  description: "Rank supervisors and labs by research fit, built on the OpenAlex scholarly graph, with a Pakistan academic-mobility observatory.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${fraunces.variable} ${inter.variable}`}>
      <body className="min-h-screen">
        <Nav />
        <main className="mx-auto max-w-7xl px-5 pb-24 pt-8">{children}</main>
        <footer className="border-t border-line py-8 text-center text-xs text-muted">
          SupervisorMatch ranks research fit and recent activity from public OpenAlex metadata. It cannot tell who is
          accepting students. Always check a lab&apos;s website before you write.
        </footer>
      </body>
    </html>
  );
}
