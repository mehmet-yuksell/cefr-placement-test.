"use client";

import { useEffect, useRef } from "react";

import { useI18n } from "@/i18n";
import { shortcutFor, type ShortcutAction } from "@/lib/shortcuts";

interface Props {
  enabled: boolean;
  onAction: (action: ShortcutAction) => void;
}

/** Listens for the test-screen shortcuts while enabled (never while a dialog is open) and shows a short hint. */
export function KeyboardShortcuts({ enabled, onAction }: Props) {
  const { t } = useI18n();
  const latest = useRef(onAction);

  useEffect(() => {
    latest.current = onAction;
  }, [onAction]);

  useEffect(() => {
    if (!enabled) return;
    const listener = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat) return;
      const action = shortcutFor(event);
      if (action === null) return;
      event.preventDefault();
      latest.current(action);
    };
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, [enabled]);

  return (
    <p className="mt-3 hidden flex-wrap items-center gap-x-3 gap-y-1 text-caption text-muted sm:flex" aria-hidden>
      <span className="font-semibold">{t("shortcuts_title")}:</span>
      <span>
        <kbd className="kbd">1</kbd>–<kbd className="kbd">4</kbd> / <kbd className="kbd">A</kbd>–
        <kbd className="kbd">D</kbd> {t("shortcut_choose")}
      </span>
      <span>
        <kbd className="kbd">5</kbd> {t("shortcut_unsure")}
      </span>
      <span>
        <kbd className="kbd">Enter</kbd> {t("shortcut_next")}
      </span>
      <span>
        <kbd className="kbd">⌫</kbd> / <kbd className="kbd">Shift</kbd>+<kbd className="kbd">←</kbd> {t("shortcut_back")}
      </span>
    </p>
  );
}
