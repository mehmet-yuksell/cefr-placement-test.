import { describe, expect, it, vi } from "vitest";

import { pyFormat } from "@/i18n/format";
import messages from "@/i18n/messages.json";

import { ApiError, createClient, NETWORK_ERROR } from "./api";
import { canView, navigatorStates } from "./navigator";

describe("pyFormat", () => {
  it("formats the Python specs used by placement.i18n", () => {
    expect(pyFormat("{minutes:02d}:{seconds:02d}", { minutes: 3, seconds: 7 })).toBe("03:07");
    expect(pyFormat("%{pct:.0f}", { pct: 66.6 })).toBe("%67");
    expect(pyFormat("θ {theta:+.2f} ± {se:.2f}", { theta: 0.5, se: 0.123 })).toBe("θ +0.50 ± 0.12");
    expect(pyFormat("θ {theta:+.2f}", { theta: -1.234 })).toBe("θ -1.23");
    expect(pyFormat("{n} / {total}", { n: 4, total: 28 })).toBe("4 / 28");
  });

  it("leaves unknown placeholders untouched", () => {
    expect(pyFormat("Hi {name}")).toBe("Hi {name}");
  });

  it("every placeholder in the catalogue uses a supported spec", () => {
    const supported = /^\{[a-z_]+(?::(?:02d|\.0f|\.2f|\+\.2f))?\}$/;
    for (const lang of ["tr", "en"] as const) {
      for (const text of Object.values(messages[lang].strings)) {
        for (const placeholder of text.match(/\{[^}]*\}/g) ?? []) expect(placeholder).toMatch(supported);
      }
    }
  });

  it("both languages define the same keys", () => {
    expect(Object.keys(messages.tr.strings).sort()).toEqual(Object.keys(messages.en.strings).sort());
  });
});

describe("navigatorStates", () => {
  it("marks current, editable, locked, next and upcoming boxes", () => {
    const states = navigatorStates({ length: 14, answered: 12, editableFrom: 10, editableTo: 12, viewPos: 11 });
    expect(states.slice(0, 10).every((s) => s === "locked")).toBe(true);
    expect(states.slice(10, 14)).toEqual(["answered", "current", "next", "upcoming"]);
  });

  it("only the frontier and the current part's answers can be viewed", () => {
    const input = { answered: 12, editableFrom: 10, editableTo: 12 };
    expect([9, 10, 11, 12, 13].map((p) => canView(p, input))).toEqual([false, true, true, true, false]);
  });
});

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

describe("api client", () => {
  it("sends the bearer token and a request id", async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse(200, { status: "ok" }));
    const client = createClient({ fetchImpl, sleep: () => Promise.resolve() });
    await client.session("tok", "abc");
    const [url, init] = fetchImpl.mock.calls[0] ?? [];
    expect(url).toBe("/api/test/session/abc");
    const headers = init?.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok");
    expect(headers["X-Request-ID"]).toMatch(/^[0-9a-f]{16,}$/);
  });

  it("turns problem responses into ApiError with the stable code", async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse(409, { code: "stage-confirmation-required", title: "x", stage: 1 }),
    );
    const client = createClient({ fetchImpl, sleep: () => Promise.resolve() });
    const error = await client.answer("t", { position: 9, item_id: "i", option_id: "o", response_time_ms: 1 }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("stage-confirmation-required");
    expect((error as ApiError).problem.stage).toBe(1);
    expect(fetchImpl).toHaveBeenCalledTimes(1); // 409 is not retried
  });

  it("retries idempotent requests on network errors and 503, then succeeds", async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new TypeError("offline"))
      .mockResolvedValueOnce(jsonResponse(503, { code: "x" }))
      .mockResolvedValueOnce(jsonResponse(200, { answered: 1 }));
    const sleep = vi.fn(() => Promise.resolve());
    const client = createClient({ fetchImpl, sleep });
    await expect(client.answer("t", { position: 0, item_id: "i", option_id: "o", response_time_ms: 1 })).resolves.toEqual({ answered: 1 });
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    expect(sleep).toHaveBeenCalledTimes(2);
  });

  it("does not retry starting a test and reports network failures", async () => {
    const fetchImpl = vi.fn<typeof fetch>().mockRejectedValue(new TypeError("offline"));
    const client = createClient({ fetchImpl, sleep: () => Promise.resolve() });
    const error = await client.start({ device_id: "A".repeat(22) }).catch((e: unknown) => e);
    expect((error as ApiError).code).toBe(NETWORK_ERROR);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("honours Retry-After on 429", async () => {
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse(429, { code: "rate-limited" }, { "retry-after": "2" }))
      .mockResolvedValueOnce(jsonResponse(200, {}));
    const sleep = vi.fn(() => Promise.resolve());
    await createClient({ fetchImpl, sleep }).meta();
    expect(sleep).toHaveBeenCalledWith(2000);
  });
});
