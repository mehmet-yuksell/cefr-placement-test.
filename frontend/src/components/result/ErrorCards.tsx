"use client";

import { Stem, stemFromText } from "@/components/Stem";
import { useI18n } from "@/i18n";
import type { ErrorCard } from "@/lib/api";

/** The (up to) three skills furthest below expectation, with why each chosen distractor is wrong. */
export function ErrorCards({ errors }: { errors: ErrorCard[] }) {
  const { t } = useI18n();
  return (
    <section className="panel" aria-labelledby="errors-title">
      <h3 id="errors-title">{t("errors_title")}</h3>
      <p className="-mt-2 mb-4 text-small text-muted">{t("errors_sub")}</p>
      {errors.length === 0 ? (
        <p className="text-muted">{t("errors_none")}</p>
      ) : (
        <ol className="grid gap-3">
          {errors.map((card, index) => (
            <li key={card.tag} className="rounded-tile border border-line p-4">
              <div className="flex items-start gap-3">
                <span
                  aria-hidden
                  className="grid h-7 w-7 shrink-0 place-items-center rounded-chip bg-warn-soft font-mono text-small font-bold text-warn"
                >
                  {index + 1}
                </span>
                <div className="min-w-0">
                  <h4 className="font-bold text-ink">{card.label}</h4>
                  <p className="text-caption text-muted">
                    {t("errors_stat", { n: card.n_items, c: card.n_correct, e: card.expected_correct.toFixed(1) })}
                  </p>
                </div>
              </div>
              <ul className="mt-3 grid gap-2.5">
                {card.mistakes.map((m) => (
                  <li key={m.item_id} className="rounded-chip bg-surface-2 px-3 py-2.5 text-small">
                    <p className="text-ink" lang="en">
                      <Stem parts={stemFromText(m.question)} />
                    </p>
                    <p className="mt-1 text-danger">
                      {t("errors_your")}: <span lang="en">{m.chosen}</span>
                    </p>
                    <p className="text-ok">
                      {t("errors_key")}: <span lang="en">{m.correct}</span>
                    </p>
                    {m.rationale && (
                      <p className="mt-1 text-ink-2">
                        <b>{t("errors_why")}:</b> <span lang="en">{m.rationale}</span>
                      </p>
                    )}
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-small text-ink-2">{card.advice}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
