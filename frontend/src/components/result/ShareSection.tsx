"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, Copy, ExternalLink, Link2, Share2, Undo2 } from "lucide-react";
import { useState } from "react";

import { useToast } from "@/components/Toast";
import { useI18n } from "@/i18n";
import type { ApiClient, Share } from "@/lib/api";
import { errorMessage } from "@/lib/problems";

interface Props {
  client: Pick<ApiClient, "share" | "revokeShare">;
  token: string;
  sessionId: string;
  initial: Share | null;
}

function linkedInUrl(url: string): string {
  return `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}`;
}

/**
 * Share the result through a revocable public link. Creating a link needs explicit consent in a dialog that
 * lists what the link reveals; the link can be copied, posted to LinkedIn, opened or revoked.
 */
export function ShareSection({ client, token, sessionId, initial }: Props) {
  const { t } = useI18n();
  const toast = useToast();
  const [share, setShare] = useState<Share | null>(initial);
  const [open, setOpen] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const url = share && typeof window !== "undefined" ? `${window.location.origin}${share.verify_path}` : "";

  async function create() {
    setBusy(true);
    try {
      setShare(await client.share(token, sessionId));
      setOpen(false);
      setConsent(false);
    } catch (error) {
      toast(errorMessage(error, t), "error");
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    setBusy(true);
    try {
      await client.revokeShare(token, sessionId);
      setShare(null);
      toast(t("share_revoked"));
    } catch (error) {
      toast(errorMessage(error, t), "error");
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast(t("err_generic"), "error");
    }
  }

  return (
    <section className="panel" aria-labelledby="share-title">
      <h3 id="share-title">{share ? t("share_active") : t("share_section_title")}</h3>
      {share ? (
        <div className="grid gap-3">
          <label className="text-small font-semibold text-ink-2" htmlFor="share-link">
            {t("share_link_label")}
          </label>
          <div className="flex gap-2">
            <input id="share-link" className="input font-mono text-small" readOnly value={url} />
            <button type="button" className="btn-secondary min-h-12 px-3" onClick={() => void copy()} aria-label={t("share_copy")}>
              {copied ? <Check aria-hidden className="h-4 w-4 text-ok" /> : <Copy aria-hidden className="h-4 w-4" />}
            </button>
          </div>
          <p className="sr-only" aria-live="polite">
            {copied ? t("share_copied") : ""}
          </p>
          <div className="flex flex-wrap gap-2">
            <a className="btn-secondary" href={linkedInUrl(url)} target="_blank" rel="noopener noreferrer">
              <ExternalLink aria-hidden className="h-4 w-4" />
              {t("share_linkedin")}
            </a>
            <a className="btn-secondary" href={share.verify_path} target="_blank" rel="noopener">
              <Link2 aria-hidden className="h-4 w-4" />
              {t("share_open")}
            </a>
            <button type="button" className="btn-ghost ml-auto text-danger" onClick={() => void revoke()} disabled={busy}>
              <Undo2 aria-hidden className="h-4 w-4" />
              {t("share_revoke")}
            </button>
          </div>
        </div>
      ) : (
        <>
          <p className="mb-3 text-small text-muted">{t("share_what")}</p>
          <button type="button" className="btn-primary" onClick={() => setOpen(true)}>
            <Share2 aria-hidden className="h-4 w-4" />
            {t("share_button")}
          </button>
        </>
      )}

      <Dialog.Root open={open} onOpenChange={(next) => !busy && setOpen(next)}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-[2px]" />
          <Dialog.Content className="card fixed left-1/2 top-1/2 z-50 w-[min(92vw,480px)] -translate-x-1/2 -translate-y-1/2 animate-pop p-6">
            <Dialog.Title className="text-lg font-extrabold text-ink">{t("share_title")}</Dialog.Title>
            <Dialog.Description className="mt-2 text-small text-ink-2">{t("share_what")}</Dialog.Description>
            <p className="mt-2 text-small text-muted">{t("share_revocable")}</p>
            <p className="mt-3 rounded-chip border border-info-line bg-info-soft px-3 py-2 text-small text-info">
              {t("verify_notice")}
            </p>
            <label className="mt-4 flex items-start gap-2.5 text-small font-semibold text-ink">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 accent-brand"
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
              />
              {t("share_consent")}
            </label>
            <div className="mt-5 flex gap-2.5">
              <Dialog.Close className="btn-secondary flex-1" disabled={busy}>
                {t("cancel_button")}
              </Dialog.Close>
              <button type="button" className="btn-primary flex-1" disabled={!consent || busy} onClick={() => void create()}>
                {t("share_create")}
              </button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </section>
  );
}
