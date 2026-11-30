"use client";

import * as Accordion from "@radix-ui/react-accordion";
import { ChevronDown, ClipboardList, Crosshair, Lock, PlayCircle, RotateCcw, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { useI18n } from "@/i18n";
import { LEVELS, LEVEL_COLORS } from "@/lib/levels";

/** Renders the `<em>…</em>` emphasis used in the hero title without injecting HTML. */
function Emphasised({ text }: { text: string }) {
  const parts = text.split(/<em>|<\/em>/);
  return (
    <>
      {parts.map((part, index) =>
        index % 2 === 1 ? (
          <em key={index} className="gradient-text not-italic">
            {part}
          </em>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}

export function Hero() {
  const { t } = useI18n();
  return (
    <div className="px-2 pb-6 pt-9 text-center">
      <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1.5 text-sm font-semibold text-ink-2">
        <i aria-hidden className="inline-block h-2 w-2 rounded-full bg-ok" />
        {t("hero_badge")}
      </span>
      <h1 className="mx-auto mb-3 mt-4 text-[clamp(2rem,5vw,3.1rem)] font-extrabold leading-[1.08] tracking-tight text-ink">
        <Emphasised text={t("hero_title")} />
      </h1>
      <p className="mx-auto max-w-[640px] text-lg leading-relaxed text-muted">{t("hero_sub")}</p>
    </div>
  );
}

export function Stats({ length }: { length: number }) {
  const { t } = useI18n();
  const cells: [string, string][] = [
    [t("stat_questions", { n: length }), t("stat_questions_label")],
    [t("stat_minutes"), t("stat_minutes_label")],
    [t("stat_levels"), t("stat_levels_label")],
    [t("stat_skills"), t("stat_skills_label")],
  ];
  return (
    <dl className="mb-2 mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
      {cells.map(([value, label]) => (
        <div key={label} className="rounded-2xl border border-line bg-surface p-4 text-center">
          <dt className="sr-only">{label}</dt>
          <dd className="text-[1.35rem] font-bold tracking-tight text-ink">{value}</dd>
          <dd className="text-[0.82rem] text-muted" aria-hidden>
            {label}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Section({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return (
    <section className="mb-4 mt-12">
      <h2 className="mb-1 text-[1.65rem] font-extrabold tracking-tight text-ink">{title}</h2>
      {sub && <p className="mb-5 text-muted">{sub}</p>}
      {children}
    </section>
  );
}

function Tile({ badge, title, text }: { badge: ReactNode; title: string; text: string }) {
  return (
    <div className="rounded-panel border border-line bg-surface p-[1.15rem]">
      {badge}
      <h3 className="mb-1.5 mt-3 text-[1.02rem] font-bold text-ink">{title}</h3>
      <p className="text-[0.92rem] leading-normal text-muted">{text}</p>
    </div>
  );
}

const STEP_KEYS = [
  ["step1_title", "step1_text"],
  ["step2_title", "step2_text"],
  ["step3_title", "step3_text"],
  ["step4_title", "step4_text"],
] as const;

export function HowItWorks() {
  const { t } = useI18n();
  return (
    <Section title={t("how_title")} sub={t("how_sub")}>
      <ol className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        {STEP_KEYS.map(([title, text], index) => (
          <li key={title}>
            <Tile
              badge={
                <span className="grid h-8 w-8 place-items-center rounded-chip bg-brand-soft font-extrabold text-brand">
                  {index + 1}
                </span>
              }
              title={t(title)}
              text={t(text)}
            />
          </li>
        ))}
      </ol>
    </Section>
  );
}

const FEATURES = [
  [ShieldCheck, "feat1_title", "feat1_text"],
  [Crosshair, "feat2_title", "feat2_text"],
  [ClipboardList, "feat3_title", "feat3_text"],
  [RotateCcw, "feat4_title", "feat4_text"],
  [PlayCircle, "feat5_title", "feat5_text"],
  [Lock, "feat6_title", "feat6_text"],
] as const;

export function Features() {
  const { t } = useI18n();
  return (
    <Section title={t("features_title")}>
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(([Icon, title, text]) => (
          <Tile
            key={title}
            badge={
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-soft text-brand">
                <Icon aria-hidden className="h-5 w-5" />
              </span>
            }
            title={t(title)}
            text={t(text)}
          />
        ))}
      </div>
    </Section>
  );
}

export function CefrLadder({ highlight }: { highlight?: string }) {
  const { t, levelGroup, cefrShort } = useI18n();
  return (
    <Section title={t("cefr_title")} sub={t("cefr_sub")}>
      <ul className="grid gap-2">
        {LEVELS.map((level) => (
          <li
            key={level}
            className={`grid grid-cols-[56px_1fr] items-center gap-3.5 rounded-2xl border bg-surface px-3.5 py-3 ${
              level === highlight ? "border-brand ring-4 ring-brand/10" : "border-line"
            }`}
          >
            <span
              className="grid h-9 place-items-center rounded-chip font-extrabold text-on-brand"
              style={{ background: LEVEL_COLORS[level] }}
            >
              {level}
            </span>
            <span>
              <b className="text-[0.92rem] text-ink">{levelGroup(level)}</b>
              <span className="block text-[0.9rem] leading-snug text-muted">{cefrShort(level)}</span>
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function Faq() {
  const { t, faq } = useI18n();
  return (
    <Section title={t("faq_title")}>
      <Accordion.Root type="multiple" className="grid gap-2">
        {faq.map(({ q, a }) => (
          <Accordion.Item key={q} value={q} className="rounded-2xl border border-line bg-surface">
            <Accordion.Header>
              <Accordion.Trigger className="group flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left font-semibold text-ink">
                {q}
                <ChevronDown aria-hidden className="h-4 w-4 shrink-0 transition group-data-[state=open]:rotate-180" />
              </Accordion.Trigger>
            </Accordion.Header>
            <Accordion.Content className="px-4 pb-4 leading-relaxed text-ink-2">{a}</Accordion.Content>
          </Accordion.Item>
        ))}
      </Accordion.Root>
    </Section>
  );
}
