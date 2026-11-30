"use client";

import * as Accordion from "@radix-ui/react-accordion";
import { Check, ChevronDown, Copy, FileDown, FileText, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { stemFromText, Stem } from "@/components/Stem";
import { useToast } from "@/components/Toast";
import { useI18n } from "@/i18n";
import type { ApiClient, Card, ResultData, ResultResponse } from "@/lib/api";

import { DomainBars } from "./DomainBars";
import { ErrorCards } from "./ErrorCards";
import { ShareSection } from "./ShareSection";

type Effort = NonNullable<ResultResponse["effort"]>;

/** The backend appends the low-effort notices last: one, plus one more in exclude mode. */
function lowEffortNotices(effort: ResultResponse["effort"]): number {
  if (!effort?.low_effort) return 0;
  return effort.mode === "exclude" ? 2 : 1;
}
import { LEVELS, levelColor } from "@/lib/levels";
import { errorMessage } from "@/lib/problems";

function percent(value: number, lang: string): string {
  const n = Math.round(value * 100);
  return lang === "tr" ? `%${n}` : `${n}%`;
}

function Hero({ result, card, response }: { result: ResultData; card: Card; response: ResultResponse }) {
  const { t, levelGroup } = useI18n();
  const seconds = Math.round(response.time_spent_s);
  const pills = [
    card.scaled_score,
    t("result_correct", { c: response.n_correct, n: result.n_answered }),
    t("result_time", { minutes: Math.floor(seconds / 60), seconds: seconds % 60 }),
  ];
  return (
    <section
      className="grid grid-cols-1 items-center justify-items-center gap-6 rounded-hero p-7 text-center text-on-brand shadow-hero animate-enter sm:grid-cols-[auto_1fr] sm:justify-items-start sm:text-left"
      style={{
        background: "linear-gradient(135deg, var(--color-brand-deep), var(--color-brand) 55%, var(--color-brand-2))",
      }}
    >
      <div
        className="grid h-[150px] w-[150px] place-items-center rounded-full"
        style={{
          background: `conic-gradient(var(--color-on-brand) ${result.scaled_score}%, color-mix(in srgb, var(--color-on-brand) 18%, transparent) 0)`,
        }}
        role="img"
        aria-label={`${result.level} · ${result.scaled_score}/100`}
      >
        <div className="grid h-[122px] w-[122px] place-items-center rounded-full bg-brand-ring text-center">
          <div>
            <b className="block text-[2.7rem] leading-none tracking-tight">{result.level}</b>
            <span className="text-[0.78rem] opacity-85">{result.scaled_score}/100</span>
          </div>
        </div>
      </div>
      <div>
        <p className="text-[0.78rem] font-bold uppercase tracking-widest opacity-80">{t("result_eyebrow")}</p>
        <h1 className="mb-2 mt-1 text-[1.6rem] font-bold tracking-tight">{levelGroup(result.level)}</h1>
        <p className="mb-3 leading-normal text-on-brand/90">{card.confidence[0]}</p>
        <ul className="flex flex-wrap justify-center gap-1.5 sm:justify-start">
          {pills.map((pill) => (
            <li key={pill} className="rounded-full bg-on-brand/15 px-3 py-1 text-[0.82rem] font-semibold">
              {pill}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Scale({ result }: { result: ResultData }) {
  const { t } = useI18n();
  const { position_pct, se_low_pct, se_high_pct } = result.scale;
  const marker = Math.min(97, Math.max(3, position_pct));
  return (
    <section className="panel">
      <h3>{t("scale_title")}</h3>
      <div className="relative pt-9" aria-hidden>
        <div className="absolute top-0 -translate-x-1/2 text-center" style={{ left: `${marker}%` }}>
          <span className="inline-block rounded-md bg-ink px-2 py-0.5 text-[0.74rem] font-bold text-on-brand">{t("you_are_here")}</span>
          <i className="mx-auto mt-0.5 block h-[22px] w-0.5 bg-ink" />
        </div>
        <div className="grid grid-cols-6 gap-[3px]">
          {LEVELS.map((level) => (
            <div key={level} className="h-3.5 rounded opacity-90" style={{ background: levelColor(level) }} />
          ))}
        </div>
        <div
          className="absolute top-9 h-3.5 rounded bg-ink/20"
          style={{ left: `${se_low_pct}%`, width: `${Math.max(se_high_pct - se_low_pct, 0.5)}%` }}
        />
        <div className="mt-1.5 grid grid-cols-6 text-center text-[0.78rem] font-bold text-muted">
          {LEVELS.map((level) => (
            <span key={level}>{level}</span>
          ))}
        </div>
      </div>
      <p className="sr-only">{result.level}</p>
    </section>
  );
}

function Probabilities({ result, card }: { result: ResultData; card: Card }) {
  const { t, lang } = useI18n();
  const border = result.borderline_with;
  const pair = border ? [result.level, border].sort((a, b) => LEVELS.indexOf(a as never) - LEVELS.indexOf(b as never)) : null;
  return (
    <section className="panel">
      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
        <h3 className="!mb-0">{t("prob_title")}</h3>
        {pair && (
          <span className="rounded-full border border-warn-line bg-warn-soft px-3 py-1 text-small font-bold text-warn" data-testid="borderline">
            {t("borderline_badge", { a: pair[0] ?? "", b: pair[1] ?? "" })}
          </span>
        )}
      </div>
      {pair && <p className="-mt-1 mb-3 text-small text-ink-2">{t("borderline_explain")}</p>}
      <ul className="grid gap-2">
        {LEVELS.map((level) => {
          const p = result.level_probabilities[level] ?? 0;
          const top = level === result.level;
          const near = level === border;
          return (
            <li
              key={level}
              data-level={level}
              data-highlight={top ? "headline" : near ? "borderline" : undefined}
              className={`grid grid-cols-[34px_1fr_48px] items-center gap-3 rounded-chip px-1 text-[0.9rem] ${near ? "bg-warn-soft" : ""}`}
            >
              <b className={top ? "text-brand" : near ? "text-warn" : "text-ink"}>{level}</b>
              <span
                className="h-2.5 overflow-hidden rounded-full bg-track"
                role="meter"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(p * 100)}
                aria-label={level}
              >
                <i className="block h-full rounded-full" style={{ width: `${p * 100}%`, background: levelColor(level) }} />
              </span>
              <em className={`text-right font-semibold not-italic ${top ? "text-brand" : near ? "text-warn" : "text-muted"}`}>
                {percent(p, lang)}
              </em>
            </li>
          );
        })}
      </ul>
      <ul className="mt-3.5 space-y-1.5">
        {card.confidence.slice(2).map((line) => (
          <li key={line} className="relative pl-5 text-[0.92rem] text-ink-2 before:absolute before:left-0 before:top-2 before:h-[7px] before:w-[7px] before:rounded-full before:bg-brand">
            {line}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Dna({ result, card }: { result: ResultData; card: Card }) {
  const { t } = useI18n();
  return (
    <section className="panel" aria-labelledby="dna-title">
      <h3 id="dna-title">{t("dna_title")}</h3>
      <p className="-mt-2 mb-4 text-small text-muted">{t("dna_sub")}</p>
      <DomainBars
        domains={result.domain_scores}
        labels={{ notEnough: t("dna_not_enough"), correct: (c, n) => t("dna_correct", { c, n }) }}
      />
      <p className="mt-3 text-[0.88rem] text-muted">{card.subskill_note}</p>
    </section>
  );
}

function EffortWarning({ effort }: { effort: Effort }) {
  const { t } = useI18n();
  return (
    <section role="alert" className="mt-4 rounded-panel border border-warn-line bg-warn-soft p-4 text-warn">
      <h3 className="font-bold">{t("effort_title")}</h3>
      <p className="mt-1 text-small">{t("low_effort_notice", { pct: effort.share * 100 })}</p>
      {effort.mode === "exclude" && <p className="mt-1 text-small">{t("low_effort_excluded", { n: effort.n_rapid })}</p>}
    </section>
  );
}

function Tags({ card }: { card: Card }) {
  const { t } = useI18n();
  const chips = (lines: string[], good: boolean) =>
    lines.length === 0 ? (
      <p className="text-[0.88rem] text-muted">{t("tags_none")}</p>
    ) : (
      <ul className="flex flex-wrap gap-1.5">
        {lines.map((line) => (
          <li key={line} className={`rounded-chip px-3 py-1.5 text-[0.88rem] font-semibold ${good ? "bg-ok-soft text-ok" : "bg-warn-soft text-warn"}`}>
            {line}
          </li>
        ))}
      </ul>
    );
  return (
    <section className="panel">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <h3>{t("strengths_title")}</h3>
          {chips(card.strengths, true)}
        </div>
        <div>
          <h3>{t("focus_title")}</h3>
          {chips(card.focus, false)}
        </div>
      </div>
      <p className="mt-3.5 text-[0.88rem] text-muted">{card.tags_note}</p>
    </section>
  );
}

function Plan({ card, hiddenNotices }: { card: Card; hiddenNotices: number }) {
  const { t } = useI18n();
  return (
    <section className="panel">
      <h3>{t("plan_title")}</h3>
      <ol className="grid gap-2.5">
        {card.action_plan.map((step, index) => (
          <li key={step} className="relative rounded-tile border border-line py-3.5 pl-13 pr-4 text-[0.95rem] leading-normal text-ink-2">
            <span aria-hidden className="absolute left-3.5 top-3 grid h-7 w-7 place-items-center rounded-lg bg-brand-soft text-[0.85rem] font-extrabold text-brand">
              {index + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
      {/* The low-effort notices come last and are shown as a banner at the top instead. */}
      {card.notices.slice(0, card.notices.length - hiddenNotices).map((notice) => (
        <p key={notice} className="mt-4 rounded-tile bg-warn-soft px-4 py-3 text-[0.9rem] text-warn">
          {notice}
        </p>
      ))}
    </section>
  );
}

function Review({ card }: { card: Card }) {
  const { t } = useI18n();
  return (
    <Accordion.Root type="single" collapsible className="mt-4">
      <Accordion.Item value="review" className="card">
        <Accordion.Header>
          <Accordion.Trigger className="group flex w-full items-center justify-between px-5 py-4 text-left font-semibold text-ink">
            {t("review_title")} ({card.missed.length})
            <ChevronDown aria-hidden className="h-4 w-4 transition group-data-[state=open]:rotate-180" />
          </Accordion.Trigger>
        </Accordion.Header>
        <Accordion.Content className="px-5 pb-5">
          {card.missed.length === 0 ? (
            <p className="text-muted">{t("review_none")}</p>
          ) : (
            <>
              <p className="text-[0.88rem] text-muted">{t("review_note")}</p>
              {card.missed.map((m) => (
                <article key={m.item_id} className="my-3 border-l-[3px] border-line py-1 pl-3.5">
                  <p>
                    <b className="text-ink">{m.item_id}</b>
                    {m.passage_title && <span className="text-muted"> · {m.passage_title}</span>}
                  </p>
                  <p className="my-1 text-ink" lang="en">
                    <Stem parts={stemFromText(m.question)} />
                  </p>
                  <p className="text-danger">
                    {t("review_your_answer")}: {m.chosen}
                  </p>
                  <p className="text-ok" lang="en">
                    {t("review_correct")}: {m.correct}
                  </p>
                  <p className="text-[0.9rem] text-muted" lang="en">
                    {m.explanation}
                  </p>
                </article>
              ))}
            </>
          )}
        </Accordion.Content>
      </Accordion.Item>
    </Accordion.Root>
  );
}

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

interface Props {
  response: ResultResponse;
  token: string;
  client: ApiClient;
}

export function ResultView({ response, token, client }: Props) {
  const { t, lang, levelGroup } = useI18n();
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState<"pdf" | "markdown" | null>(null);
  const { result, card } = response;

  if (!result || !card) {
    return (
      <section className="card p-7">
        <h1 className="text-xl font-bold text-ink">{t("card_title")}</h1>
        <p className="mt-3 rounded-xl bg-warn-soft px-4 py-3 text-warn" role="status">
          {t("no_result", { n: response.answered, min: response.min_items })}
        </p>
        <Link href="/" className="btn-primary mt-5">
          <RotateCcw aria-hidden className="h-4 w-4" />
          {t("retake_button")}
        </Link>
      </section>
    );
  }

  const copyText = t("copy_text", { level: result.level, group: levelGroup(result.level), score: result.scaled_score });

  async function copy() {
    try {
      await navigator.clipboard.writeText(copyText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast(t("err_generic"), "error");
    }
  }

  async function fetchFile(kind: "pdf" | "markdown") {
    setDownloading(kind);
    try {
      const blob = await client.resultFile(token, response.session_id, lang, kind);
      download(blob, `result-card-${lang}.${kind === "pdf" ? "pdf" : "md"}`);
    } catch (error) {
      toast(errorMessage(error, t), "error");
    } finally {
      setDownloading(null);
    }
  }

  return (
    <>
      <Hero result={result} card={card} response={response} />
      {response.effort?.low_effort && <EffortWarning effort={response.effort} />}
      <Scale result={result} />
      <Probabilities result={result} card={card} />
      <section className="panel">
        <h3>{t("can_do_title")}</h3>
        <ul className="list-disc space-y-1 pl-5 text-ink-2">
          {card.can_do.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </section>
      <Dna result={result} card={card} />
      <ErrorCards errors={response.errors} />
      <Tags card={card} />
      <Plan card={card} hiddenNotices={lowEffortNotices(response.effort)} />
      <Review card={card} />
      <ShareSection client={client} token={token} sessionId={response.session_id} initial={response.share} />

      <section className="panel">
        <h3>{t("copy_title")}</h3>
        <div className="flex items-start gap-2">
          <p className="flex-1 rounded-xl bg-surface-2 px-3.5 py-3 font-mono text-[0.9rem] text-ink">{copyText}</p>
          <button type="button" className="btn-secondary min-h-11 px-3" onClick={() => void copy()} aria-label={t("copy_button")}>
            {copied ? <Check aria-hidden className="h-4 w-4 text-ok" /> : <Copy aria-hidden className="h-4 w-4" />}
            <span className="sr-only" aria-live="polite">
              {copied ? t("copied") : ""}
            </span>
          </button>
        </div>
      </section>

      <section className="card mt-4 grid gap-2.5 p-5 sm:grid-cols-2">
        <Link href="/" className="btn-primary">
          <RotateCcw aria-hidden className="h-4 w-4" />
          {t("retake_button")}
        </Link>
        <button type="button" className="btn-secondary" disabled={downloading !== null} onClick={() => void fetchFile("markdown")}>
          <FileText aria-hidden className="h-4 w-4" />
          {t("download_button")}
        </button>
        <button type="button" className="btn-primary sm:col-span-2" disabled={downloading !== null} onClick={() => void fetchFile("pdf")}>
          <FileDown aria-hidden className="h-4 w-4" />
          {t("download_pdf_button")}
        </button>
      </section>

      <p className="mt-4 rounded-2xl border border-info-line bg-info-soft px-4 py-3 text-[0.92rem] text-info">
        <b>{t("disclaimer_title")}.</b> {card.disclaimer}
      </p>
    </>
  );
}
