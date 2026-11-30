"use client";

import { Clock } from "lucide-react";

import { useI18n, type MessageKey } from "@/i18n";
import { formatClock, useElapsed } from "@/lib/useElapsed";

interface HeaderProps {
  position: number;
  total: number;
  /** The adaptive part (null: a linear form, which has no parts). */
  stage: number | null;
  stageSizes: number[];
  answered: number;
  type: string;
}

/** Question counter, part and type tags, and a progress bar split into the parts (one bar for a linear form). */
export function QuestionHeader({ position, total, stage, stageSizes, answered, type }: HeaderProps) {
  const { t } = useI18n();
  const segments = stageSizes.map((size, index) => {
    const start = stageSizes.slice(0, index).reduce((sum, n) => sum + n, 0);
    return { size, done: Math.min(Math.max(answered - start, 0), size) };
  });
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[1.05rem] font-extrabold text-ink" aria-live="polite">
          {position + 1} <small className="font-semibold text-muted">/ {total}</small>
        </p>
        <div className="flex flex-wrap gap-1.5">
          {stage !== null && <span className="tag-brand">{t(`stage_${stage}` as MessageKey)}</span>}
          <span className="tag">{t(`type_${type}` as MessageKey)}</span>
        </div>
      </div>
      <div
        className="mt-3 flex gap-1"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={answered}
        aria-label={t("progress", { n: answered, total })}
      >
        {segments.map(({ size, done }, index) => (
          <div key={index} className="h-2 overflow-hidden rounded-full bg-track" style={{ flex: size }}>
            <i
              className="block h-full rounded-full transition-[width] duration-300"
              style={{
                width: `${(100 * done) / size}%`,
                background: "linear-gradient(90deg, var(--color-brand), var(--color-brand-2))",
              }}
            />
          </div>
        ))}
      </div>
    </div>
  );
}

/** Live clock of the time spent on the test (drift-free; starts from the server's figure on load). */
export function Timer({ baseSeconds }: { baseSeconds: number }) {
  const { t } = useI18n();
  const elapsed = useElapsed(baseSeconds);
  return (
    <p className="flex items-center gap-1.5 text-sm font-semibold text-muted">
      <Clock aria-hidden className="h-4 w-4" />
      <span>{t("timer_label")}</span>
      <time
        className="rounded-full border border-line bg-surface px-2.5 py-0.5 tabular-nums text-ink"
        dateTime={`PT${elapsed}S`}
      >
        {formatClock(elapsed)}
      </time>
    </p>
  );
}
