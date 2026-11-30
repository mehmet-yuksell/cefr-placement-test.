"use client";

import { Headphones, Loader2, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useI18n } from "@/i18n";
import type { ApiClient } from "@/lib/api";

interface Props {
  client: Pick<ApiClient, "audio">;
  token: string;
  itemId: string;
  maxPlays: number;
  plays: number;
  onPlay: (plays: number) => void;
}

/**
 * A deliberately minimal player for listening items.
 *
 * There are no native controls, so the test-taker cannot seek or change the speed; a rate change from elsewhere
 * (media keys, extensions) is reset to 1. A play is counted when it starts and is reported to the server with
 * the answer, which refuses more than `maxPlays`. Progress is shown but cannot be dragged.
 */
export function AudioPlayer({ client, token, itemId, maxPlays, plays, onPlay }: Props) {
  const { t } = useI18n();
  const audio = useRef<HTMLAudioElement>(null);
  const [source, setSource] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const left = Math.max(0, maxPlays - plays);

  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    client
      .audio(token, itemId)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setSource(url);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
      if (url !== null) URL.revokeObjectURL(url);
    };
  }, [client, token, itemId]);

  async function play() {
    const element = audio.current;
    if (element === null || left === 0 || playing) return;
    element.currentTime = 0;
    element.playbackRate = 1;
    onPlay(plays + 1);
    setPlaying(true);
    try {
      await element.play();
    } catch {
      setPlaying(false);
    }
  }

  return (
    <section aria-label={t("audio_label")} className="mb-4 rounded-tile border border-line bg-surface-2 p-4">
      <audio
        ref={audio}
        src={source ?? undefined}
        preload="auto"
        onEnded={() => {
          setPlaying(false);
          setProgress(1);
        }}
        onPause={() => setPlaying(false)}
        onRateChange={(event) => {
          event.currentTarget.playbackRate = 1;
        }}
        onTimeUpdate={(event) => {
          const { currentTime, duration } = event.currentTarget;
          setProgress(duration > 0 ? currentTime / duration : 0);
        }}
      />
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn-primary min-h-11"
          onClick={() => void play()}
          disabled={source === null || left === 0 || playing}
          aria-describedby={`plays-${itemId}`}
        >
          {playing ? (
            <Loader2 aria-hidden className="h-4 w-4 animate-spin" />
          ) : plays === 0 ? (
            <Play aria-hidden className="h-4 w-4" />
          ) : (
            <Headphones aria-hidden className="h-4 w-4" />
          )}
          {playing ? t("audio_playing") : plays === 0 ? t("audio_play") : t("audio_play_again")}
        </button>
        <p id={`plays-${itemId}`} className="text-small font-semibold text-ink-2" aria-live="polite">
          {left > 0 ? t("audio_plays_left", { n: left }) : t("audio_no_plays_left")}
        </p>
      </div>
      <div
        className="mt-3 h-1.5 overflow-hidden rounded-full bg-track"
        role="progressbar"
        aria-label={t("audio_label")}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress * 100)}
      >
        <i className="block h-full rounded-full bg-brand transition-[width]" style={{ width: `${progress * 100}%` }} />
      </div>
      <p className="note">
        {error ? t("audio_error") : source === null ? t("audio_loading") : t("audio_rules", { n: maxPlays })}
      </p>
    </section>
  );
}
