"use client";

import Link from "next/link";

import { LANGS, useI18n } from "@/i18n";
import { PRIVACY_PATH } from "@/i18n/privacy";

export function TopBar() {
  const { lang, setLang, t } = useI18n();
  return (
    <header className="flex items-center justify-between gap-3 py-1">
      <Link href="/" className="flex items-center gap-2.5 rounded-xl">
        <span
          aria-hidden="true"
          className="grid h-9 w-9 place-items-center rounded-chip text-base font-extrabold text-on-brand shadow-raised"
          style={{ background: "linear-gradient(135deg, var(--color-brand), var(--color-brand-2))" }}
        >
          S
        </span>
        <span className="leading-tight">
          <span className="block text-[1.12rem] font-extrabold text-ink">{t("brand")}</span>
          <span className="block text-[0.78rem] font-medium text-muted">{t("brand_tag")}</span>
        </span>
      </Link>
      <div role="group" aria-label={t("language_switch")} className="flex rounded-full border border-line bg-surface p-[3px]">
        {LANGS.map((code) => (
          <button
            key={code}
            type="button"
            onClick={() => setLang(code)}
            aria-pressed={lang === code}
            className={`rounded-full px-3.5 py-1 text-[0.82rem] font-bold tracking-wide ${
              lang === code ? "bg-brand-soft text-brand" : "text-muted hover:text-ink"
            }`}
          >
            {code.toUpperCase()}
          </button>
        ))}
      </div>
    </header>
  );
}

export function Footer() {
  const { t, lang } = useI18n();
  return (
    <footer className="mt-12 border-t border-line pt-5 text-center text-sm text-muted">
      <p>{t("footer")}</p>
      <p className="mt-1 text-xs">
        <Link href={PRIVACY_PATH[lang]} className="font-semibold underline-offset-2 hover:text-ink hover:underline">
          {t("privacy_link")}
        </Link>
        <span aria-hidden> · </span>
        {t("footer_credit")}
      </p>
    </footer>
  );
}
