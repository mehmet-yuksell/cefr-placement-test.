"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { use, useEffect, useState } from "react";

import { ResultView } from "@/components/result/ResultView";
import { Footer, TopBar } from "@/components/TopBar";
import { useI18n } from "@/i18n";
import { api, type ResultResponse } from "@/lib/api";
import { errorMessage } from "@/lib/problems";
import { loadSession } from "@/lib/storage";

export default function ResultPage({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = use(params);
  const { t, lang } = useI18n();
  const [response, setResponse] = useState<ResultResponse | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The card is localised on the server, so it is fetched again when the language changes.
  useEffect(() => {
    const stored = loadSession();
    if (stored === null || stored.sessionId !== sessionId) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setError(t("err_result_missing"));
      return;
    }
    setToken(stored.token);
    let cancelled = false;
    api
      .result(stored.token, sessionId, lang)
      .then((loaded) => {
        if (!cancelled) {
          setResponse(loaded);
          setError(null);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(errorMessage(caught, t));
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId, lang, t]);

  return (
    <>
      <TopBar />
      <main id="main" className="mt-4">
        {error !== null ? (
          <div className="card p-7 text-center" role="alert">
            <p className="text-lg font-semibold text-ink">{error}</p>
            <Link href="/" className="btn-primary mt-5">
              {t("home_button")}
            </Link>
          </div>
        ) : response && token ? (
          <ResultView response={response} token={token} client={api} />
        ) : (
          <p className="card flex items-center justify-center gap-2 p-10 text-muted" role="status">
            <Loader2 aria-hidden className="h-5 w-5 animate-spin" />
            {t("loading")}
          </p>
        )}
      </main>
      <Footer />
    </>
  );
}
