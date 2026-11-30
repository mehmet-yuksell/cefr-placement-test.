"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { pyFormat, type FormatValues } from "./format";
import messages from "./messages.json";
import { uiStrings, type UiKey } from "./ui";

export type Lang = "tr" | "en";
export const LANGS: readonly Lang[] = ["tr", "en"];
export const DEFAULT_LANG: Lang = "tr";
const STORAGE_KEY = "placement.lang";

type Catalogue = (typeof messages)["tr"];
const catalogues: Record<Lang, Catalogue> = messages;

/** Backend strings (messages.json, from placement/i18n.py) or frontend-only strings (ui.ts). */
export type MessageKey = keyof Catalogue["strings"] | UiKey;

const strings: Record<Lang, Record<MessageKey, string>> = {
  tr: { ...catalogues.tr.strings, ...uiStrings.tr },
  en: { ...catalogues.en.strings, ...uiStrings.en },
};

export interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, values?: FormatValues) => string;
  levelGroup: (level: string) => string;
  cefrShort: (level: string) => string;
  faq: readonly { q: string; a: string }[];
}

export function translate(lang: Lang, key: MessageKey, values?: FormatValues): string {
  return pyFormat(strings[lang][key], values);
}

function isLang(value: unknown): value is Lang {
  return value === "tr" || value === "en";
}

const I18nContext = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(DEFAULT_LANG);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      // Restoring a persisted preference after hydration is the intended pattern here.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (isLang(stored)) setLangState(stored);
    } catch {
      /* storage blocked: keep the default */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* ignore */
    }
  }, []);

  const value = useMemo<I18n>(() => {
    const catalogue = catalogues[lang];
    const groups: Record<string, string> = catalogue.levelGroups;
    const short: Record<string, string> = catalogue.cefrShort;
    return {
      lang,
      setLang,
      t: (key, values) => translate(lang, key, values),
      levelGroup: (level) => groups[level] ?? level,
      cefrShort: (level) => short[level] ?? "",
      faq: catalogue.faq,
    };
  }, [lang, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  const value = useContext(I18nContext);
  if (value === null) throw new Error("useI18n must be used inside <I18nProvider>");
  return value;
}
