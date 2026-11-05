export const dynamic = "force-dynamic";

/** Liveness of the web process itself (the API has its own probes). */
export function GET(): Response {
  return Response.json({ status: "ok" });
}
