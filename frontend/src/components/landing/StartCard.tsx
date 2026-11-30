"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type SyntheticEvent } from "react";

import { useI18n } from "@/i18n";
import { api as defaultClient, ApiError, type ApiClient } from "@/lib/api";
import { deviceId } from "@/lib/device";
import { loadGoogleIdentity } from "@/lib/google";
import { errorMessage } from "@/lib/problems";
import { loadSession, saveSession } from "@/lib/storage";

interface Pending {
  answered: number;
  length: number;
  canResume: boolean;
  /** The Google credential the pending test was found with (null: this browser's id). */
  credential: string | null;
}

interface BeginOptions {
  resume?: boolean;
  forceNew?: boolean;
  credential?: string | null;
}

/**
 * Starts the test without asking for anything: this browser's random id identifies the user.
 * When the API announces a Google client id, an optional "Continue with Google" lets a signed-in
 * user resume on another device. Google's script is loaded only after that button is clicked.
 */
export function StartCard({ client = defaultClient }: { client?: ApiClient }) {
  const { t, lang } = useI18n();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [googleClientId, setGoogleClientId] = useState<string | null>(null);
  const [googleOpen, setGoogleOpen] = useState(false);
  const googleSlot = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    client
      .meta()
      .then((meta) => {
        if (live) setGoogleClientId(meta.google_client_id ?? null);
      })
      .catch(() => {
        /* no meta: the test still starts without Google */
      });
    return () => {
      live = false;
    };
  }, [client]);

  async function begin({ resume = false, forceNew = false, credential = null }: BeginOptions) {
    setBusy(true);
    setError(null);
    try {
      const stored = loadSession();
      const identity = credential !== null ? { google_credential: credential } : { device_id: deviceId() };
      const started = await client.start({
        ...identity,
        resume,
        force_new: forceNew,
        resume_token: stored?.token ?? null,
      });
      saveSession({ token: started.token, sessionId: started.session.session_id });
      router.push(started.resumed ? "/test?resumed=1" : "/test");
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "resumable-session-exists") {
        const p = caught.problem;
        setPending({
          answered: Number(p.answered),
          length: Number(p.length),
          canResume: p.can_resume === true,
          credential,
        });
      } else {
        setError(errorMessage(caught, t));
      }
      setBusy(false);
    }
  }

  async function openGoogle() {
    const slot = googleSlot.current;
    if (googleClientId === null || slot === null) return;
    setError(null);
    setGoogleOpen(true);
    try {
      const google = await loadGoogleIdentity();
      google.initialize({
        client_id: googleClientId,
        callback: (response) => {
          if (response.credential) void begin({ credential: response.credential });
          else setError(t("google_failed"));
        },
        ux_mode: "popup",
        auto_select: false,
        itp_support: true,
      });
      google.renderButton(slot, {
        type: "standard",
        theme: "outline",
        size: "large",
        text: "continue_with",
        shape: "pill",
        locale: lang,
        width: Math.min(400, slot.offsetWidth || 320),
      });
    } catch {
      setGoogleOpen(false);
      setError(t("google_unavailable"));
    }
  }

  function onSubmit(event: SyntheticEvent) {
    event.preventDefault();
    void begin({});
  }

  return (
    <section aria-labelledby="start-title" className="card border-t-4 border-t-brand p-5 sm:p-7">
      <h2 id="start-title" className="sr-only">
        {t("start_button")}
      </h2>
      <form onSubmit={onSubmit} noValidate>
        {error && (
          <p role="alert" className="mb-3 rounded-xl bg-danger-soft px-3.5 py-2.5 text-sm font-semibold text-danger">
            {error}
          </p>
        )}
        {pending ? (
          <div>
            <p className="note">
              {pending.canResume
                ? t("resume_found", { n: pending.answered, total: pending.length })
                : t("resume_other_browser")}
            </p>
            <div className="mt-3 flex flex-col gap-2.5 sm:flex-row">
              {pending.canResume && (
                <button
                  type="button"
                  className="btn-primary flex-1"
                  disabled={busy}
                  onClick={() => void begin({ resume: true, credential: pending.credential })}
                >
                  {t("resume_button")}
                </button>
              )}
              <button
                type="button"
                className={pending.canResume ? "btn-secondary flex-1" : "btn-primary flex-1"}
                disabled={busy}
                onClick={() => void begin({ forceNew: true, credential: pending.credential })}
              >
                {t("fresh_button")}
              </button>
            </div>
          </div>
        ) : (
          <button type="submit" className="btn-primary w-full" disabled={busy}>
            {busy ? <Loader2 aria-hidden className="h-5 w-5 animate-spin" /> : null}
            {t("start_button")}
            {!busy && <ArrowRight aria-hidden className="h-5 w-5" />}
          </button>
        )}
        <p className="note mt-3">{t("cta_note")}</p>
      </form>
      {googleClientId !== null && pending === null && (
        <div className="mt-5" data-testid="google-signin">
          <p className="mb-3 flex items-center gap-3 text-small font-semibold uppercase tracking-wide text-muted">
            <span aria-hidden className="h-px flex-1 bg-line" />
            {t("google_divider")}
            <span aria-hidden className="h-px flex-1 bg-line" />
          </p>
          {!googleOpen && (
            <button type="button" className="btn-secondary w-full" disabled={busy} onClick={() => void openGoogle()}>
              {t("google_button")}
            </button>
          )}
          <div ref={googleSlot} className="flex justify-center" />
          <p className="note mt-2">{t("google_optional")}</p>
        </div>
      )}
    </section>
  );
}
