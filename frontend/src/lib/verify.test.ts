import { describe, expect, it, vi } from "vitest";

import { fetchVerified, isShareId } from "./verify";

const ID = "Ab_-".repeat(9) + "xy"; // 38 URL-safe characters

function respond(status: number, body: unknown = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("fetchVerified", () => {
  it("rejects malformed ids without calling the API", async () => {
    const fetchImpl = vi.fn<typeof fetch>();
    for (const bad of ["", "short", `${ID}x`, "../../etc/passwd".padEnd(38, "a"), `${ID.slice(0, 37)}!`]) {
      expect(isShareId(bad)).toBe(false);
      expect(await fetchVerified(bad, "tr", fetchImpl)).toBeNull();
    }
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("turns 404 (forged, unknown or revoked) into null so the page can 404", async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(respond(404, { code: "share-not-found" }));
    expect(await fetchVerified(ID, "en", fetchImpl)).toBeNull();
    expect(fetchImpl.mock.calls[0]?.[0]).toMatch(new RegExp(`/api/verify/${ID}\\?lang=en$`));
  });

  it("returns the public fields and fails loudly on server errors", async () => {
    const body = { level: "B2", level_group: "x", scaled_score: 51, domains: [], completed_on: "2026-11-30", test_version: "0.2.0", notice: "n" };
    expect(await fetchVerified(ID, "tr", vi.fn<typeof fetch>().mockResolvedValue(respond(200, body)))).toEqual(body);
    await expect(fetchVerified(ID, "tr", vi.fn<typeof fetch>().mockResolvedValue(respond(500)))).rejects.toThrow("500");
  });
});
