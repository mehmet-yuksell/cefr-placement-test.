/**
 * Server-side reader for shared results (used by the verify page and its OpenGraph image).
 *
 * It calls the API directly (API_ORIGIN), not through the browser proxy. A malformed id is rejected without a
 * request; 404 (forged, unknown or revoked) becomes null so the page can answer with its own 404.
 */
import type { Lang } from "@/i18n/core";

import type { Verified } from "./api";

const SHARE_ID = /^[A-Za-z0-9_-]{38}$/;
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

export function isShareId(value: string): boolean {
  return SHARE_ID.test(value);
}

export async function fetchVerified(
  shareId: string,
  lang: Lang,
  fetchImpl: typeof fetch = fetch,
): Promise<Verified | null> {
  if (!isShareId(shareId)) return null;
  const response = await fetchImpl(`${API_ORIGIN}/api/verify/${shareId}?lang=${lang}`, {
    cache: "no-store",
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(10_000),
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`verify request failed with ${response.status}`);
  return (await response.json()) as Verified;
}
