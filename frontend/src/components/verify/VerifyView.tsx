import { ShieldAlert } from "lucide-react";
import Link from "next/link";

import { translate, type Lang } from "@/i18n/core";
import { PRIVACY_PATH } from "@/i18n/privacy";
import type { Verified } from "@/lib/api";
import { levelColor } from "@/lib/levels";

/**
 * The public view of a shared result. Rendered on the server from the fields the API returns and nothing else;
 * the "estimate, not a certificate, identity not verified" notice is shown before the level.
 */
export function VerifyView({ data, lang, shareId }: { data: Verified; lang: Lang; shareId: string }) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const date = new Date(`${data.completed_on}T00:00:00Z`).toLocaleDateString(lang === "tr" ? "tr-TR" : "en-GB", {
    year: "numeric",
    month: "long",
    day: "numeric",
    timeZone: "UTC",
  });
  return (
    <main id="main" lang={lang} className="mt-6">
      <header className="flex items-center justify-between gap-3">
        <p className="text-small font-bold uppercase tracking-wider text-muted">{t("verify_title")}</p>
        <nav aria-label={t("language_switch")} className="flex gap-1 text-small font-bold">
          {(["tr", "en"] as const).map((code) => (
            <Link
              key={code}
              href={`/verify/${shareId}?lang=${code}`}
              aria-current={code === lang ? "page" : undefined}
              className={`rounded-full px-3 py-1 ${code === lang ? "bg-brand-soft text-brand" : "text-muted hover:text-ink"}`}
            >
              {code.toUpperCase()}
            </Link>
          ))}
        </nav>
      </header>

      <p className="mt-4 flex items-start gap-2 rounded-panel border border-info-line bg-info-soft px-4 py-3 text-small font-semibold text-info" role="note">
        <ShieldAlert aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
        {data.notice}
      </p>

      <section className="card mt-4 animate-enter p-6 sm:p-8">
        <p className="text-caption font-bold uppercase tracking-wider text-muted">{t("verify_level")}</p>
        <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <span className="font-mono text-[3.4rem] font-bold leading-none" style={{ color: levelColor(data.level) }}>
            {data.level}
          </span>
          <span className="text-title font-bold text-ink">{data.level_group}</span>
        </div>
        <dl className="mt-6 grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-caption font-semibold text-muted">{t("verify_score")}</dt>
            <dd className="font-mono text-lead font-bold text-ink">{data.scaled_score}/100</dd>
          </div>
          <div>
            <dt className="text-caption font-semibold text-muted">{t("verify_date")}</dt>
            <dd className="text-lead font-semibold text-ink">{date}</dd>
          </div>
          <div>
            <dt className="text-caption font-semibold text-muted">{t("verify_version")}</dt>
            <dd className="font-mono text-small text-ink-2">{data.test_version}</dd>
          </div>
        </dl>
        <h2 className="mt-6 text-caption font-bold uppercase tracking-wider text-muted">{t("verify_domains")}</h2>
        <ul className="mt-2 grid gap-2 sm:grid-cols-3">
          {data.domains.map((d) => (
            <li key={d.domain} className="flex items-center justify-between rounded-tile border border-line px-4 py-3">
              <span className="font-semibold text-ink">{d.label}</span>
              <span className="font-mono font-bold" style={{ color: d.level ? levelColor(d.level) : undefined }}>
                {d.level ?? <span className="text-small font-semibold text-muted">{t("dna_not_enough")}</span>}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <p className="mt-6 text-center">
        <Link href="/" className="btn-primary">
          {t("verify_take")}
        </Link>
      </p>
      <footer className="mt-10 border-t border-line pt-5 text-center text-small text-muted">
        <p>{t("footer")}</p>
        <Link href={PRIVACY_PATH[lang]} className="mt-1 inline-block font-semibold hover:text-ink hover:underline">
          {t("privacy_link")}
        </Link>
      </footer>
    </main>
  );
}
