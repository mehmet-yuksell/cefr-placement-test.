"use client";

import * as RadioGroup from "@radix-ui/react-radio-group";

import { useI18n } from "@/i18n";
import type { Question } from "@/lib/api";

const LETTERS = "ABCDEFGH";

interface Props {
  question: Question;
  value: string | null;
  disabled?: boolean;
  onChange: (optionId: string) => void;
}

/** Lettered option cards plus a dashed "I'm not sure" card (arrow keys move, Space selects). */
export function OptionList({ question, value, disabled, onChange }: Props) {
  const { t, lang: uiLang } = useI18n();
  const unsure = question.unsure_option_id;
  const items = [
    ...question.options.map((option, index) => ({ id: option.id, text: option.text, badge: LETTERS[index] ?? "•", unsure: false })),
    { id: unsure, text: t("unsure_label"), badge: "?", unsure: true },
  ];
  return (
    <RadioGroup.Root
      aria-label={t("choose_option")}
      value={value ?? ""}
      onValueChange={onChange}
      disabled={disabled}
      className="flex flex-col gap-2.5"
    >
      {items.map((item) => {
        const selected = value === item.id;
        return (
          <RadioGroup.Item
            key={item.id}
            value={item.id}
            className={`group relative flex min-h-[58px] w-full items-center rounded-[14px] border-[1.5px] py-3.5 pl-14 pr-4 text-left transition
              ${item.unsure && !selected ? "border-dashed bg-[#fcfcfd]" : ""}
              ${selected ? "border-brand bg-brand-soft ring-4 ring-indigo-500/10" : "border-line bg-white hover:border-indigo-200 hover:bg-[#fbfbff]"}`}
          >
            <span
              aria-hidden
              className={`absolute left-3.5 top-1/2 grid h-[1.95rem] w-[1.95rem] -translate-y-1/2 place-items-center rounded-[10px] text-sm font-bold
                ${selected ? "bg-brand text-white" : "bg-slate-100 text-ink-2"}`}
            >
              {item.badge}
            </span>
            <span
              lang={item.unsure ? uiLang : "en"}
              className={item.unsure ? "text-[0.98rem] text-muted" : "text-[1.04rem] leading-snug text-ink"}
            >
              {item.text}
            </span>
          </RadioGroup.Item>
        );
      })}
    </RadioGroup.Root>
  );
}
