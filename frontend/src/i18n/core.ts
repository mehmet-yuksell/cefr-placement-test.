/**
 * Framework-free translation core, usable from server components, route handlers and the browser alike.
 * The React context in `./index.tsx` builds on it.
 */
import { pyFormat, type FormatValues } from "./format";
import messages from "./messages.json";
import { uiStrings, type UiKey } from "./ui";

export type Lang = "tr" | "en";
export const LANGS: readonly Lang[] = ["tr", "en"];
export const DEFAULT_LANG: Lang = "tr";

type Catalogue = (typeof messages)["tr"];
export const catalogues: Record<Lang, Catalogue> = messages;

/** Backend strings (messages.json, from placement/i18n.py) or frontend-only strings (ui.ts). */
export type MessageKey = keyof Catalogue["strings"] | UiKey;

const strings: Record<Lang, Record<MessageKey, string>> = {
  tr: { ...catalogues.tr.strings, ...uiStrings.tr },
  en: { ...catalogues.en.strings, ...uiStrings.en },
};

export function translate(lang: Lang, key: MessageKey, values?: FormatValues): string {
  return pyFormat(strings[lang][key], values);
}

export function levelGroupFor(lang: Lang, level: string): string {
  const groups: Record<string, string> = catalogues[lang].levelGroups;
  return groups[level] ?? level;
}

export function isLang(value: unknown): value is Lang {
  return value === "tr" || value === "en";
}
