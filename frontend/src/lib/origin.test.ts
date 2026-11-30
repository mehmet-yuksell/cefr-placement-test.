import { describe, expect, it } from "vitest";

import { apiOrigin, publicBaseUrl } from "./origin";

describe("origin", () => {
  it("prefers explicit settings, then the Vercel production domain, then local defaults", () => {
    const vercel = { VERCEL_PROJECT_PRODUCTION_URL: "seviye.example.com" };
    expect(apiOrigin({ API_ORIGIN: "http://api:8000", ...vercel })).toBe("http://api:8000");
    expect(apiOrigin(vercel)).toBe("https://seviye.example.com");
    expect(apiOrigin({})).toBe("http://127.0.0.1:8000");
    expect(publicBaseUrl({ PUBLIC_BASE_URL: "https://a.example", ...vercel })).toBe("https://a.example");
    expect(publicBaseUrl(vercel)).toBe("https://seviye.example.com");
    expect(publicBaseUrl({})).toBe("http://localhost:3000");
  });
});
