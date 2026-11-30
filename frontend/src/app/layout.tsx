import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { ToastProvider } from "@/components/Toast";
import { I18nProvider } from "@/i18n";
import { publicBaseUrl } from "@/lib/origin";

// Self-hosted variable fonts (no CDN): Inter for text, JetBrains Mono for codes and shortcuts.
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";

import "./globals.css";

export const metadata: Metadata = {
  // Absolute base for OpenGraph image URLs (shared results): set PUBLIC_BASE_URL to the public address.
  metadataBase: new URL(publicBaseUrl()),
  title: "İngilizce Seviye Testi · English Placement Test",
  description: "CEFR-aligned adaptive English placement test (A1–C2) in about 15 minutes.",
  robots: { index: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#4f46e5" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="tr">
      <body>
        <I18nProvider>
          <ToastProvider>
            <a
              href="#main"
              className="sr-only rounded-lg bg-surface px-3 py-2 font-semibold focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50"
            >
              Skip to content
            </a>
            <div className="mx-auto max-w-[900px] px-4 pb-16 pt-4 sm:px-5">{children}</div>
          </ToastProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
