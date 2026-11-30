import type { DomainScore } from "@/lib/api";
import { LEVELS, levelColor } from "@/lib/levels";

interface Labels {
  notEnough: string;
  correct: (c: number, n: number) => string;
}

/**
 * Horizontal bars, one per skill domain, placed on the A1-C2 scale (a radar chart with three axes would distort
 * areas and is hard to read). A suppressed domain shows "not enough questions" instead of a guess.
 */
export function DomainBars({ domains, labels }: { domains: DomainScore[]; labels: Labels }) {
  return (
    <ul className="grid gap-4">
      {domains.map((d) => {
        const shown = !d.suppressed && d.level !== null && d.position_pct !== null;
        return (
          <li key={d.domain} data-domain={d.domain} data-suppressed={!shown}>
            <div className="mb-1.5 flex items-baseline justify-between gap-3">
              <span className="font-semibold text-ink">{d.label}</span>
              {shown ? (
                <span className="font-mono text-small font-bold" style={{ color: levelColor(d.level) }}>
                  {d.level}
                </span>
              ) : (
                <span className="text-small font-semibold text-muted">{labels.notEnough}</span>
              )}
            </div>
            <div
              className="relative h-3 overflow-hidden rounded-full bg-track"
              role="img"
              aria-label={shown ? `${d.label}: ${d.level ?? ""}` : `${d.label}: ${labels.notEnough}`}
            >
              <div aria-hidden className="absolute inset-0 grid grid-cols-6">
                {LEVELS.map((level) => (
                  <span key={level} className="border-r border-surface last:border-r-0" />
                ))}
              </div>
              {shown && (
                <i
                  className="absolute inset-y-0 left-0 block rounded-full transition-[width] duration-500"
                  style={{ width: `${Math.max(d.position_pct ?? 0, 3)}%`, background: levelColor(d.level) }}
                />
              )}
            </div>
            <div aria-hidden className="mt-1 grid grid-cols-6 text-center font-mono text-[0.68rem] text-subtle">
              {LEVELS.map((level) => (
                <span key={level}>{level}</span>
              ))}
            </div>
            <p className="text-caption text-muted">{labels.correct(d.n_correct, d.n_items)}</p>
          </li>
        );
      })}
    </ul>
  );
}
