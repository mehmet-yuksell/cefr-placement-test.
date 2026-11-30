"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";

type Tone = "info" | "error";
interface ToastItem {
  id: number;
  text: string;
  tone: Tone;
}

const ToastContext = createContext<((text: string, tone?: Tone) => void) | null>(null);
const LIFETIME_MS = 5000;

/** Non-modal notifications, announced to screen readers through a live region. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const show = useCallback((text: string, tone: Tone = "info") => {
    const id = nextId.current++;
    setItems((current) => [...current.slice(-2), { id, text, tone }]);
    setTimeout(() => setItems((current) => current.filter((item) => item.id !== id)), LIFETIME_MS);
  }, []);

  const value = useMemo(() => show, [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        role="status"
        className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4"
      >
        {items.map((item) => (
          <div
            key={item.id}
            className={`pointer-events-auto max-w-md animate-enter rounded-control px-4 py-3 text-sm font-semibold shadow-pop ${
              item.tone === "error" ? "bg-danger text-on-brand" : "bg-ink text-on-brand"
            }`}
          >
            {item.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): (text: string, tone?: Tone) => void {
  const value = useContext(ToastContext);
  if (value === null) throw new Error("useToast must be used inside <ToastProvider>");
  return value;
}
