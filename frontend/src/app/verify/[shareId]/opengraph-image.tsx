import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { ImageResponse } from "next/og";

import { DEFAULT_LANG, translate } from "@/i18n/core";
import { levelColor } from "@/lib/levels";
import { fetchVerified } from "@/lib/verify";

export const runtime = "nodejs";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt = "CEFR-aligned English level (estimate)";

/** Local Inter files (no font CDN): latin plus latin-ext for Turkish letters such as ğ, ş, ı and İ. */
async function fonts() {
  const dir = join(process.cwd(), "assets", "og-fonts");
  const load = (file: string) => readFile(join(dir, file));
  const [regular, regularExt, bold, boldExt] = await Promise.all([
    load("inter-latin-400-normal.woff"),
    load("inter-latin-ext-400-normal.woff"),
    load("inter-latin-700-normal.woff"),
    load("inter-latin-ext-700-normal.woff"),
  ]);
  return [
    { name: "Inter", data: regular, weight: 400 as const, style: "normal" as const },
    { name: "InterExt", data: regularExt, weight: 400 as const, style: "normal" as const },
    { name: "Inter", data: bold, weight: 700 as const, style: "normal" as const },
    { name: "InterExt", data: boldExt, weight: 700 as const, style: "normal" as const },
  ];
}

export default async function Image({ params }: { params: Promise<{ shareId: string }> }) {
  const { shareId } = await params;
  const lang = DEFAULT_LANG;
  const data = await fetchVerified(shareId, lang);
  if (data === null) return new Response("Not found", { status: 404 });
  const accent = levelColor(data.level);
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px 72px",
          // Separate family names per subset, so a Turkish letter in bold text gets the bold latin-ext face.
          fontFamily: "Inter, InterExt",
          color: "#0f172a",
          background: "linear-gradient(135deg, #eef2ff 0%, #ffffff 55%, #f5f3ff 100%)",
        }}
      >
        <div style={{ display: "flex", fontSize: 30, fontWeight: 700, color: "#4f46e5" }}>{translate(lang, "brand")}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 48 }}>
          <div style={{ display: "flex", fontSize: 200, fontWeight: 700, color: accent, lineHeight: 1 }}>{data.level}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", fontSize: 48, fontWeight: 700 }}>{data.level_group}</div>
            <div style={{ display: "flex", fontSize: 30, color: "#334155" }}>
              {`${translate(lang, "verify_score")}: ${data.scaled_score}/100`}
            </div>
            <div style={{ display: "flex", gap: 16, fontSize: 26, color: "#334155" }}>
              {data.domains.map((d) => (
                <span key={d.domain} style={{ display: "flex" }}>{`${d.label} ${d.level ?? "–"}`}</span>
              ))}
            </div>
          </div>
        </div>
        <div
          style={{
            display: "flex",
            fontSize: 28,
            fontWeight: 700,
            color: "#0c4a6e",
            background: "#f0f9ff",
            border: "2px solid #bae6fd",
            borderRadius: 16,
            padding: "14px 22px",
          }}
        >
          {translate(lang, "og_estimate")}
        </div>
      </div>
    ),
    { ...size, fonts: await fonts() },
  );
}
