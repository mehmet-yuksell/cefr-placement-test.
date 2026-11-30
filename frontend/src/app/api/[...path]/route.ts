/**
 * Same-origin proxy to the placement API.
 *
 * The browser only ever talks to this origin, so no CORS is needed, the API
 * address is runtime configuration (API_ORIGIN) rather than a build-time
 * constant, and the API itself need not be exposed publicly.
 */
import type { NextRequest } from "next/server";

import { apiOrigin } from "@/lib/origin";

export const dynamic = "force-dynamic";

const API_ORIGIN = apiOrigin();
const TIMEOUT_MS = 15_000;
const REQUEST_HEADERS = ["accept", "authorization", "content-type", "if-match", "x-request-id", "x-forwarded-for"];
const RESPONSE_HEADERS = [
  "cache-control",
  "content-disposition",
  "content-type",
  "etag",
  "retry-after",
  "www-authenticate",
  "x-request-id",
];

type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, context: Context): Promise<Response> {
  const { path } = await context.params;
  const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, API_ORIGIN);
  target.search = request.nextUrl.search;

  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return Response.json(
      {
        type: "urn:placement:problem:upstream-unavailable",
        title: "The API is unavailable",
        status: 502,
        code: "upstream-unavailable",
        instance: request.nextUrl.pathname,
      },
      { status: 502, headers: { "content-type": "application/problem+json" } },
    );
  }

  const out = new Headers();
  for (const name of RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) out.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

export { proxy as DELETE, proxy as GET, proxy as POST };
