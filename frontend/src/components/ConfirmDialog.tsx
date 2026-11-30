"use client";

import * as Dialog from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

interface Props {
  open: boolean;
  title: string;
  description: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Accessible modal confirmation (focus trap, Escape to cancel, labelled title and description). */
export function ConfirmDialog({ open, title, description, confirmLabel, cancelLabel, busy, onConfirm, onCancel }: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={(next) => !next && onCancel()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-[2px]" />
        <Dialog.Content className="card fixed left-1/2 top-1/2 z-50 animate-pop w-[min(92vw,460px)] -translate-x-1/2 -translate-y-1/2 p-6">
          <Dialog.Title className="text-lg font-extrabold text-ink">{title}</Dialog.Title>
          <Dialog.Description className="mt-2 rounded-xl border border-warn-line bg-warn-soft px-3.5 py-3 text-[0.95rem] font-semibold text-warn">
            {description}
          </Dialog.Description>
          <div className="mt-5 flex gap-2.5">
            <button type="button" className="btn-secondary flex-1" onClick={onCancel} disabled={busy}>
              {cancelLabel}
            </button>
            <button type="button" className="btn-primary flex-1" onClick={onConfirm} disabled={busy} data-autofocus>
              {confirmLabel}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
