"use client";

import { useEffect, useRef, useState } from "react";

const monotonic = () => performance.now();

/**
 * Seconds elapsed since `baseSeconds` was measured, without drift.
 *
 * The value is derived from a monotonic clock (`performance.now()`) instead
 * of counting interval ticks, so throttled background tabs, slow renders or
 * a sleeping laptop cannot make it fall behind. Ticks are aligned to the next
 * whole second, and the value is recomputed when the tab becomes visible.
 */
export function useElapsed(baseSeconds: number, running = true, now: () => number = monotonic): number {
  const anchor = useRef<{ base: number; at: number } | null>(null);
  const [elapsed, setElapsed] = useState(Math.floor(baseSeconds));

  useEffect(() => {
    anchor.current = { base: baseSeconds, at: now() };
    const current = () => {
      const a = anchor.current ?? { base: baseSeconds, at: now() };
      return a.base + (now() - a.at) / 1000;
    };
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = () => {
      const value = current();
      setElapsed(Math.floor(value));
      if (running) timer = setTimeout(tick, 1000 - ((value * 1000) % 1000) + 5);
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        clearTimeout(timer);
        tick();
      }
    };
    tick();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [baseSeconds, running, now]);

  return elapsed;
}

export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
