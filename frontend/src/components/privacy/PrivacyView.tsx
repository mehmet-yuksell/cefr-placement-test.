import Link from "next/link";

import { translate, type Lang } from "@/i18n/core";
import { privacy } from "@/i18n/privacy";

/** The privacy notice in one language (rendered on the server; the text lives in src/i18n/privacy.ts). */
export function PrivacyView({ lang }: { lang: Lang }) {
  const content = privacy[lang];
  return (
    <main id="main" lang={lang} className="mt-6">
      <header className="flex items-center justify-between gap-3">
        <Link href="/" className="text-small font-bold text-brand hover:underline">
          ← {content.back}
        </Link>
        <Link href={content.other.href} hrefLang={lang === "tr" ? "en" : "tr"} className="text-small font-bold text-muted hover:text-ink">
          {content.other.label}
        </Link>
      </header>
      <article className="card mt-5 p-5 sm:p-8">
        <h1 className="text-[1.6rem] font-extrabold leading-tight text-ink">{content.title}</h1>
        <p className="note mt-1">{content.updated}</p>
        <p className="mt-4 text-ink">{content.intro}</p>
        {content.sections.map((section) => (
          <section key={section.title} className="mt-6">
            <h2 className="text-[1.08rem] font-bold text-ink">{section.title}</h2>
            {section.paragraphs?.map((text) => (
              <p key={text} className="mt-2 text-ink">
                {text}
              </p>
            ))}
            {section.items && (
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-ink">
                {section.items.map((text) => (
                  <li key={text}>{text}</li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </article>
      <footer className="mt-10 border-t border-line pt-5 text-center text-small text-muted">
        <p>{translate(lang, "footer")}</p>
        <p className="mt-1 text-xs">{translate(lang, "footer_credit")}</p>
      </footer>
    </main>
  );
}
