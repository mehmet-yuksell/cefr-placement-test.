/**
 * Keyboard shortcuts of the test screen, as a pure function of the key event.
 *
 * - `1`-`4` or `A`-`D` choose an option, `5` chooses "I'm not sure".
 * - `Enter` goes to the next question. At a part end that opens the confirmation dialog (the caller's
 *   normal "next" path); it never skips it.
 * - `Backspace` or `Shift+←` goes back. Plain arrows are left to the radio group, which uses them to move
 *   between options.
 *
 * Nothing fires while typing in a field, with Ctrl/Alt/Meta held, or (for Enter) when focus is on a button or
 * link, whose own activation would otherwise run twice.
 */
export type ShortcutAction =
  | { kind: "choose"; index: number }
  | { kind: "unsure" }
  | { kind: "next" }
  | { kind: "back" };

export interface KeyLike {
  key: string;
  shiftKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
  target: EventTarget | null;
}

const LETTERS = ["a", "b", "c", "d"];

function isEditable(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

function activatesOnEnter(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  // Radix radio items are buttons with role="radio"; they ignore Enter, so it may mean "next" there.
  if (target.getAttribute("role") === "radio") return false;
  return target.tagName === "BUTTON" || target.tagName === "A";
}

export function shortcutFor(event: KeyLike): ShortcutAction | null {
  if (event.ctrlKey || event.altKey || event.metaKey || isEditable(event.target)) return null;
  const key = event.key;
  if (key >= "1" && key <= "4" && key.length === 1) return { kind: "choose", index: Number(key) - 1 };
  if (key === "5") return { kind: "unsure" };
  const letter = LETTERS.indexOf(key.toLowerCase());
  if (letter >= 0 && key.length === 1) return { kind: "choose", index: letter };
  if (key === "Enter") return activatesOnEnter(event.target) ? null : { kind: "next" };
  if (key === "Backspace" || (key === "ArrowLeft" && event.shiftKey)) return { kind: "back" };
  return null;
}
