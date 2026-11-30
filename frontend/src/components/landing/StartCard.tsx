"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type SyntheticEvent } from "react";

import { useI18n } from "@/i18n";
import { api, ApiError } from "@/lib/api";
import { errorMessage } from "@/lib/problems";
import { loadSession, saveSession } from "@/lib/storage";

interface Pending {
  email: string;
  answered: number;
  length: number;
  canResume: boolean;
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function StartCard() {
  const { t, lang } = useI18n();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);

  async function begin(options: { resume?: boolean; forceNew?: boolean }) {
    const address = email.trim();
    if (!EMAIL.test(address)) {
      setError(t("invalid_email"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const stored = loadSession();
      const started = await api.start({
        email: address,
        resume: options.resume ?? false,
        force_new: options.forceNew ?? false,
        resume_token: stored?.token ?? null,
      });
      saveSession({ token: started.token, sessionId: started.session.session_id, email: address });
      router.push(started.resumed ? "/test?resumed=1" : "/test");
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "resumable-session-exists") {
        const p = caught.problem;
        setPending({
          email: address,
          answered: Number(p.answered),
          length: Number(p.length),
          canResume: p.can_resume === true,
        });
      } else {
        setError(errorMessage(caught, t));
      }
      setBusy(false);
    }
  }

  function onSubmit(event: SyntheticEvent) {
    event.preventDefault();
    void begin({});
  }

  const showPending = pending !== null && pending.email === email.trim();

  return (
    <section aria-labelledby="start-title" className="card border-t-4 border-t-brand p-5 sm:p-7">
      <h2 id="start-title" className="sr-only">
        {t("start_button")}
      </h2>
      <form onSubmit={onSubmit} noValidate>
        <label htmlFor="email" className="mb-1.5 block font-semibold text-ink">
          {t("email_label")}
        </label>
        <input
          id="email"
          name="email"
          type="email"
          inputMode="email"
          autoComplete="email"
          required
          maxLength={254}
          className="input"
          value={email}
          placeholder={lang === "tr" ? "ornek@eposta.com" : "you@example.com"}
          aria-describedby="email-help"
          aria-invalid={error !== null}
          onChange={(event) => setEmail(event.target.value)}
        />
        <p id="email-help" className="note">
          {t("email_help")}
        </p>
        {error && (
          <p role="alert" className="mt-3 rounded-xl bg-danger-soft px-3.5 py-2.5 text-sm font-semibold text-danger">
            {error}
          </p>
        )}
        {showPending ? (
          <div className="mt-4">
            <p className="note">
              {pending.canResume
                ? t("resume_found", { n: pending.answered, total: pending.length })
                : t("resume_other_browser")}
            </p>
            <div className="mt-3 flex flex-col gap-2.5 sm:flex-row">
              {pending.canResume && (
                <button type="button" className="btn-primary flex-1" disabled={busy} onClick={() => void begin({ resume: true })}>
                  {t("resume_button")}
                </button>
              )}
              <button
                type="button"
                className={pending.canResume ? "btn-secondary flex-1" : "btn-primary flex-1"}
                disabled={busy}
                onClick={() => void begin({ forceNew: true })}
              >
                {t("fresh_button")}
              </button>
            </div>
          </div>
        ) : (
          <button type="submit" className="btn-primary mt-4 w-full" disabled={busy}>
            {busy ? <Loader2 aria-hidden className="h-5 w-5 animate-spin" /> : null}
            {t("start_button")}
            {!busy && <ArrowRight aria-hidden className="h-5 w-5" />}
          </button>
        )}
        <p className="note mt-3">{t("cta_note")}</p>
      </form>
    </section>
  );
}
