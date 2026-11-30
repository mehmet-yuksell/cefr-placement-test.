"use client";

import { useI18n, type MessageKey } from "@/i18n";
import { CLICKABLE, type BoxState } from "@/lib/navigator";

const BOX: Record<BoxState, string> = {
  current: "border-brand bg-brand text-on-brand ring-[3px] ring-brand/25",
  answered: "border-brand-line bg-brand-soft text-brand hover:border-brand",
  open: "border-dashed border-brand bg-surface text-brand hover:bg-brand-soft",
  upcoming: "border-dashed border-line-strong bg-transparent text-subtle",
};

const LABEL: Record<BoxState, MessageKey> = {
  current: "nav_current",
  answered: "nav_answered",
  open: "nav_open",
  upcoming: "nav_upcoming",
};

interface Props {
  states: BoxState[];
  onSelect: (position: number) => void;
  disabled?: boolean;
}

/**
 * The 1..N question boxes. State is conveyed by shape, an icon and the
 * accessible name, not by colour alone; boxes that cannot be opened are disabled.
 */
export function Navigator({ states, onSelect, disabled }: Props) {
  const { t } = useI18n();
  return (
    <nav aria-label={t("nav_label")} className="mt-5">
      <h2 className="mb-2 text-[0.78rem] font-bold uppercase tracking-wider text-muted">{t("nav_label")}</h2>
      <ol className="flex flex-wrap gap-1.5">
        {states.map((state, position) => {
          const clickable = CLICKABLE.has(state) && !disabled;
          return (
            <li key={position}>
              <button
                type="button"
                onClick={() => onSelect(position)}
                disabled={!clickable}
                aria-current={state === "current" ? "step" : undefined}
                aria-label={t(LABEL[state], { n: position + 1 })}
                title={t(LABEL[state], { n: position + 1 })}
                data-state={state}
                className={`grid h-9 w-9 place-items-center rounded-chip border-[1.5px] text-[0.82rem] sm:h-10 sm:w-10 sm:text-[0.85rem] font-bold transition disabled:cursor-not-allowed ${BOX[state]}`}
              >
                {position + 1}
              </button>
            </li>
          );
        })}
      </ol>
      <Legend states={states} />
    </nav>
  );
}

/** Explains the box styles; "upcoming" only when later parts exist (adaptive form). */
function Legend({ states }: { states: BoxState[] }) {
  const { t } = useI18n();
  const order: BoxState[] = ["current", "answered", "open", ...(states.includes("upcoming") ? (["upcoming"] as const) : [])];
  return (
    <ul className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5 text-[0.78rem] text-muted" aria-hidden>
      {order.map((state) => (
        <li key={state} className="inline-flex items-center gap-1.5">
          <i className={`inline-block h-3.5 w-3.5 rounded border-[1.5px] ${BOX[state]} ring-0`} />
          {t(LABEL[state], { n: "" }).split(":").slice(1).join(":").trim()}
        </li>
      ))}
    </ul>
  );
}
