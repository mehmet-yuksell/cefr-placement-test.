/**
 * The random id this browser uses instead of an email.
 *
 * 128 random bits (base64url), created once and kept in localStorage, so the
 * same browser can resume an unfinished test and gets new questions on a
 * retake. It identifies a browser, not a person; the server stores only a
 * keyed hash of it. If storage is blocked a fresh id is used for this page
 * load (the test still works, but cannot be resumed after closing the tab).
 */
const KEY = "placement.device";
const VALID = /^[A-Za-z0-9_-]{22,128}$/;

let memory: string | null = null;

export function newDeviceId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function deviceId(): string {
  try {
    const stored = window.localStorage.getItem(KEY);
    if (stored !== null && VALID.test(stored)) return stored;
    const created = newDeviceId();
    window.localStorage.setItem(KEY, created);
    return created;
  } catch {
    memory ??= newDeviceId();
    return memory;
  }
}
