// Runtime proxy to the SupervisorMatch FastAPI backend.
// Locally the backend runs on 127.0.0.1:8000; on Vercel SM_API_URL points at the always-on cloud API
// (deploy/vercel-api, Vercel project "supervisormatch-api"), so live search does not depend on the laptop.
// If the backend is unreachable we return 503 and the client falls back to the baked snapshot.
import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

const API = process.env.SM_API_URL || (process.env.VERCEL ? "" : "http://127.0.0.1:8000");

async function proxy(req: NextRequest, path: string[]) {
  if (!API) return offline();
  const url = `${API.replace(/\/$/, "")}/api/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  try {
    const res = await fetch(url, {
      method: req.method,
      headers: { "content-type": req.headers.get("content-type") || "application/json" },
      body: req.method === "GET" ? undefined : await req.text(),
      cache: "no-store",
      signal: AbortSignal.timeout(55_000),
    });
    const body = await res.arrayBuffer();
    return new Response(body, { status: res.status, headers: { "content-type": res.headers.get("content-type") || "application/json" } });
  } catch {
    return offline();
  }
}

function offline() {
  return Response.json(
    { detail: "Live search is temporarily unavailable. Precomputed pages still work; please try again in a moment.", offline: true },
    { status: 503 },
  );
}

export async function GET(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return proxy(req, (await ctx.params).path);
}

export async function POST(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return proxy(req, (await ctx.params).path);
}
