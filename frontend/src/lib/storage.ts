/**
 * Where this browser keeps its test credentials.
 *
 * localStorage (not sessionStorage) so a test survives closing the tab, which
 * is what lets the browser that started a test resume it. The server stores
 * only a hash of the token's id and rotates it on resume; resuming still
 * requires the email. All access is guarded: storage can be blocked.
 */
const KEY = "placement.session";

export interface StoredSession {
  token: string;
  sessionId: string;
  email: string;
}

function isStored(value: unknown): value is StoredSession {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.token === "string" && typeof v.sessionId === "string" && typeof v.email === "string";
}

export function loadSession(): StoredSession | null {
  try {
    const raw = window.localStorage.getItem(KEY);
    const parsed: unknown = raw === null ? null : JSON.parse(raw);
    return isStored(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function saveSession(session: StoredSession): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(session));
  } catch {
    /* storage blocked: the test still works in this tab */
  }
}

export function clearSession(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
