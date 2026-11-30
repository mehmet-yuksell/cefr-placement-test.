"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { catalogues, DEFAULT_LANG, isLang, levelGroupFor, translate, type Lang, type MessageKey } from "./core";
import type { FormatValues } from "./format";

export { DEFAULT_LANG, LANGS, translate } from "./core";
export type { Lang, MessageKey } from "./core";

const STORAGE_KEY = "placement.lang";

export interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, values?: FormatValues) => string;
  levelGroup: (level: string) => string;
  cefrShort: (level: string) => string;
  faq: readonly { q: string; a: string }[];
}

const I18nContext = createContext<I18n | null>(null);

export function I18nProvider({ children, initialLang }: { children: ReactNode; initialLang?: Lang }) {
  const [lang, setLangState] = useState<Lang>(initialLang ?? DEFAULT_LANG);

  useEffect(() => {
    if (initialLang !== undefined) return; // the page chose the language (e.g. ?lang= on a shared result)
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      // Restoring a persisted preference after hydration is the intended pattern here.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      if (isLang(stored)) setLangState(stored);
    } catch {
      /* storage blocked: keep the default */
    }
  }, [initialLang]);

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
    const short: Record<string, string> = catalogue.cefrShort;
    return {
      lang,
      setLang,
      t: (key, values) => translate(lang, key, values),
      levelGroup: (level) => levelGroupFor(lang, level),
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
