import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV !== "production";

// Optional Google sign-in (Google Identity Services). The script is loaded only after the user clicks
// "Continue with Google"; these exact paths are the only third-party origins the pages may use.
const gis = "https://accounts.google.com/gsi/";

// Next.js needs inline scripts for hydration; everything else is same-origin, apart from the GIS paths.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""} ${gis}client`,
  `style-src 'self' 'unsafe-inline' ${gis}style`,
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self' ${gis}`,
  `frame-src ${gis}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // The OG image route reads these fonts from disk; make sure the standalone build ships them.
  outputFileTracingIncludes: { "/verify/**": ["./assets/og-fonts/**"] },
  reactStrictMode: true,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          // GIS checks the page origin; "strict-origin-when-cross-origin" sends only the origin to other sites,
          // so share ids in /verify URLs never leave the site.
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default config;
