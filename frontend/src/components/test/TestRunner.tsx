"use client";

import { ArrowLeft, ArrowRight, Loader2, LogOut } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type SyntheticEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Stem } from "@/components/Stem";
import { useToast } from "@/components/Toast";
import { useI18n, type MessageKey } from "@/i18n";
import { api, ApiError, type ApiClient, type Question, type Session } from "@/lib/api";
import { canView, navigatorStates } from "@/lib/navigator";
import { errorMessage } from "@/lib/problems";
import type { ShortcutAction } from "@/lib/shortcuts";
import { loadSession, type StoredSession } from "@/lib/storage";
import testConfig from "@/lib/test-config.json";

import { AudioPlayer } from "./AudioPlayer";
import { KeyboardShortcuts } from "./KeyboardShortcuts";
import { Navigator } from "./Navigator";
import { OptionList } from "./OptionList";
import { QuestionHeader, Timer } from "./QuestionHeader";

const RELOAD_CODES = new Set(["concurrent-modification", "precondition-failed", "invalid-stage-transition"]);
const FATAL_CODES = new Set(["session-expired", "authentication-failed", "session-not-found", "session-unrecoverable"]);

interface Confirmation {
  ends: "stage" | "test";
  from: number;
  to: number;
}

function without(record: Record<string, string>, key: string): Record<string, string> {
  const copy = { ...record };
  // eslint-disable-next-line @typescript-eslint/no-dynamic-delete
  delete copy[key];
  return copy;
}

function stageEnds(sizes: number[]): number[] {
  let sum = 0;
  return sizes.map((size) => (sum += size));
}

export function TestRunner({ client = api }: { client?: ApiClient }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const router = useRouter();

  const [creds, setCreds] = useState<StoredSession | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [baseSeconds, setBaseSeconds] = useState(0);
  const [viewPos, setViewPos] = useState(0);
  const [questions, setQuestions] = useState<Record<string, Question>>({});
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [fatal, setFatal] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Confirmation | null>(null);
  const [quitOpen, setQuitOpen] = useState(false);
  const [plays, setPlays] = useState<Record<string, number>>({});
  const shownAt = useRef(0);

  const goToResult = useCallback((id: string) => router.push(`/result/${encodeURIComponent(id)}`), [router]);

  const fail = useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.code === "session-closed" && session) {
        goToResult(session.session_id);
      } else if (error instanceof ApiError && FATAL_CODES.has(error.code)) {
        setFatal(errorMessage(error, t));
      } else {
        toast(errorMessage(error, t), "error");
      }
    },
    [goToResult, session, t, toast],
  );

  // Load the session this browser started.
  useEffect(() => {
    const stored = loadSession();
    if (stored === null) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setFatal(t("err_session_lost"));
      return;
    }
    setCreds(stored);
    let cancelled = false;
    client
      .session(stored.token, stored.sessionId)
      .then((loaded) => {
        if (cancelled) return;
        if (loaded.finished) {
          goToResult(loaded.session_id);
          return;
        }
        setSession(loaded);
        setBaseSeconds(loaded.time_spent_s);
        setViewPos(loaded.answered);
        if (window.location.search.includes("resumed=1")) toast(t("resumed_toast"));
      })
      .catch((error: unknown) => {
        if (!cancelled) setFatal(errorMessage(error, t));
      });
    return () => {
      cancelled = true;
    };
    // Load once per mount; language changes must not reload the test.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const itemId = session?.positions[viewPos]?.item_id ?? null;
  const question = itemId ? questions[itemId] : undefined;

  // Fetch the question on screen (each item once; the cache keeps the stored choice up to date).
  useEffect(() => {
    if (!creds || !itemId || questions[itemId]) return;
    let cancelled = false;
    client
      .question(creds.token, itemId)
      .then((loaded) => {
        if (!cancelled) setQuestions((current) => ({ ...current, [loaded.item_id]: loaded }));
      })
      .catch((error: unknown) => {
        if (!cancelled) fail(error);
      });
    return () => {
      cancelled = true;
    };
  }, [client, creds, itemId, questions, fail]);

  useEffect(() => {
    shownAt.current = performance.now();
  }, [itemId]);

  const reload = useCallback(async () => {
    if (!creds) return;
    const fresh = await client.session(creds.token, creds.sessionId);
    setSession(fresh);
    setQuestions({});
    setViewPos(fresh.answered);
  }, [client, creds]);

  const navInput = session && {
    answered: session.answered,
    editableFrom: session.editable_from,
    editableTo: session.editable_to,
  };
  const states = useMemo(
    () => (session && navInput ? navigatorStates({ ...navInput, length: session.length, viewPos }) : []),
    // navInput is derived from session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [session, viewPos],
  );

  if (fatal !== null) {
    return (
      <div className="card p-7 text-center" role="alert">
        <p className="text-lg font-semibold text-ink">{fatal}</p>
        <Link href="/" className="btn-primary mt-5">
          {t("home_button")}
        </Link>
      </div>
    );
  }
  if (!session || !creds || !navInput) {
    return (
      <p className="card flex items-center justify-center gap-2 p-10 text-muted" role="status">
        <Loader2 aria-hidden className="h-5 w-5 animate-spin" />
        {t("loading")}
      </p>
    );
  }

  const frontier = session.answered;
  const selected = itemId ? (drafts[itemId] ?? question?.selected_option_id ?? null) : null;
  const ends = stageEnds(session.stage_sizes);
  const atFrontier = viewPos === frontier;
  const endsPart = atFrontier && ends.includes(frontier + 1);
  const stage = (question?.stage ?? session.current_stage) || 1;
  const canGoBack = viewPos > 0 && canView(viewPos - 1, navInput);
  const token = creds.token;
  const playCount = question?.has_audio ? (plays[question.item_id] ?? question.plays_used ?? 0) : null;

  function goTo(position: number) {
    if (!navInput || !canView(position, navInput)) return;
    setViewPos(position);
  }

  function elapsedMs(): number {
    return Math.max(0, Math.round(performance.now() - shownAt.current));
  }

  async function submit(confirmStageEnd: boolean) {
    if (!question || !selected || !session) return;
    setBusy(true);
    try {
      const next = await client.answer(token, {
        position: viewPos,
        item_id: question.item_id,
        option_id: selected,
        response_time_ms: elapsedMs(),
        confirm_stage_end: confirmStageEnd,
        play_count: playCount,
      });
      setQuestions((current) => ({ ...current, [question.item_id]: { ...question, selected_option_id: selected } }));
      setDrafts((current) => without(current, question.item_id));
      setConfirm(null);
      if (next.finished) {
        goToResult(next.session_id);
        return;
      }
      setSession(next);
      const moved = viewPos < frontier ? viewPos + 1 : next.answered;
      setViewPos(canView(moved, { answered: next.answered, editableFrom: next.editable_from, editableTo: next.editable_to }) ? moved : next.answered);
      if (next.stage_completed) {
        const first = ends[next.stage_completed - 2] ?? 0;
        toast(t(`stage_toast_${next.stage_completed + 1}` as MessageKey, { a: first + 1, b: next.answered }));
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === "stage-confirmation-required") {
        const p = error.problem;
        setConfirm({ ends: p.ends_test === true ? "test" : "stage", from: Number(p.first_position) + 1, to: Number(p.last_position) + 1 });
      } else if (error instanceof ApiError && RELOAD_CODES.has(error.code)) {
        toast(errorMessage(error, t), "error");
        await reload().catch(fail);
      } else {
        fail(error);
      }
    } finally {
      setBusy(false);
    }
  }

  function onNext(event?: SyntheticEvent) {
    event?.preventDefault();
    if (!question || !selected || busy) return;
    if (!atFrontier) {
      if (selected === question.selected_option_id) {
        setDrafts((current) => without(current, question.item_id));
        goTo(viewPos + 1);
      } else {
        void submit(false);
      }
      return;
    }
    if (endsPart) {
      const start = ends.filter((end) => end <= frontier).at(-1) ?? 0;
      setConfirm({ ends: frontier + 1 === session?.length ? "test" : "stage", from: start + 1, to: frontier + 1 });
      return;
    }
    void submit(false);
  }

  function onShortcut(action: ShortcutAction) {
    if (!question || busy) return;
    const choose = (optionId: string | undefined) => {
      if (optionId !== undefined) setDrafts((current) => ({ ...current, [question.item_id]: optionId }));
    };
    if (action.kind === "choose") choose(question.options[action.index]?.id);
    else if (action.kind === "unsure") choose(question.unsure_option_id);
    else if (action.kind === "next") onNext();
    else if (canGoBack) goTo(viewPos - 1);
  }

  async function quit() {
    setBusy(true);
    try {
      const closed = await client.finish(token, true);
      goToResult(closed.session_id);
    } catch (error) {
      fail(error);
      setBusy(false);
    }
  }

  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-3">
        <button type="button" className="btn-ghost" onClick={() => setQuitOpen(true)} disabled={busy}>
          <LogOut aria-hidden className="h-4 w-4" />
          {t("quit_button")}
        </button>
        <Timer baseSeconds={baseSeconds} />
      </div>

      <form className="card p-5 sm:p-7" onSubmit={onNext} aria-busy={busy || !question}>
        <QuestionHeader
          position={viewPos}
          total={session.length}
          stage={stage}
          stageSizes={session.stage_sizes}
          answered={frontier}
          type={question?.type ?? "cloze"}
        />
        {question ? (
          <div className="mt-5" lang="en">
            {question.has_audio && question.max_plays !== null && (
              <div lang={lang}>
                <AudioPlayer
                  client={client}
                  token={token}
                  itemId={question.item_id}
                  maxPlays={question.max_plays}
                  plays={playCount ?? 0}
                  onPlay={(count) => setPlays((current) => ({ ...current, [question.item_id]: count }))}
                />
              </div>
            )}
            {question.passage && question.passage.paragraphs.length > 0 && (
              <section
                aria-label={question.passage.title}
                className="mb-4 max-h-[340px] overflow-auto rounded-tile border border-line bg-surface-2 px-4 py-4"
                tabIndex={0}
              >
                <h3 className="mb-2 text-[0.8rem] font-bold uppercase tracking-wider text-muted">{question.passage.title}</h3>
                {question.passage.paragraphs.map((paragraph, index) => (
                  <p key={index} className="mb-2 text-[1.01rem] leading-[1.7] text-ink">
                    {paragraph}
                  </p>
                ))}
              </section>
            )}
            {question.instruction && (
              <p className="mb-2 mt-1 text-[0.8rem] font-bold uppercase tracking-wider text-brand">{question.instruction}</p>
            )}
            <p className="mb-4 text-[1.15rem] font-semibold leading-normal tracking-tight text-ink sm:text-[1.32rem]" id="stem">
              <Stem parts={question.stem} />
            </p>
            <OptionList
              question={question}
              value={selected}
              disabled={busy}
              onChange={(optionId) => setDrafts((current) => ({ ...current, [question.item_id]: optionId }))}
            />
            <p className="note" lang={lang}>
              {t("unsure_note")}
            </p>
          </div>
        ) : (
          <p className="flex items-center gap-2 py-12 text-muted" role="status">
            <Loader2 aria-hidden className="h-5 w-5 animate-spin" />
            {t("loading")}
          </p>
        )}

        <div className="mt-5 flex gap-2.5">
          <button type="button" className="btn-secondary flex-1" disabled={!canGoBack || busy} onClick={() => goTo(viewPos - 1)}>
            <ArrowLeft aria-hidden className="h-4 w-4" />
            {t("back_button")}
          </button>
          <button type="submit" className="btn-primary flex-1" disabled={!selected || busy}>
            {busy ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : null}
            {t("next_button")}
            {!busy && <ArrowRight aria-hidden className="h-4 w-4" />}
          </button>
        </div>
        <p className="note">{t("no_back_note")}</p>

        <KeyboardShortcuts enabled={question !== undefined && confirm === null && !quitOpen && !busy} onAction={onShortcut} />

        <Navigator states={states} onSelect={goTo} disabled={busy} />
      </form>

      <ConfirmDialog
        open={confirm !== null}
        title={t(confirm?.ends === "test" ? "confirm_test_title" : "confirm_stage_title")}
        description={confirm?.ends === "test" ? t("confirm_test") : t("confirm_stage", { a: confirm?.from ?? 1, b: confirm?.to ?? 1 })}
        confirmLabel={t(confirm?.ends === "test" ? "finish_test_button" : "finish_stage_button")}
        cancelLabel={t("review_button")}
        busy={busy}
        onConfirm={() => void submit(true)}
        onCancel={() => setConfirm(null)}
      />
      <ConfirmDialog
        open={quitOpen}
        title={t("quit_confirm_title")}
        description={t("quit_help", { min: testConfig.minItemsForResult })}
        confirmLabel={t("quit_confirm_button")}
        cancelLabel={t("cancel_button")}
        busy={busy}
        onConfirm={() => void quit()}
        onCancel={() => setQuitOpen(false)}
      />
    </>
  );
}
