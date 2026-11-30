/**
 * Optional Google sign-in through Google Identity Services (GIS).
 *
 * The GIS script is loaded only after the user asks to sign in with Google, so
 * a visitor who never clicks it sends nothing to Google. GIS hands back an ID
 * token (the "credential"); the API verifies it and keeps only a keyed hash of
 * the account id. The token's email, name and picture are never used.
 */
export const GIS_SRC = "https://accounts.google.com/gsi/client";

export interface CredentialResponse {
  credential?: string;
}

interface GoogleId {
  initialize(config: {
    client_id: string;
    callback: (response: CredentialResponse) => void;
    ux_mode?: "popup" | "redirect";
    auto_select?: boolean;
    itp_support?: boolean;
  }): void;
  renderButton(
    parent: HTMLElement,
    options: { type?: "standard"; theme?: "outline"; size?: "large"; text?: "signin_with" | "continue_with"; shape?: "pill"; locale?: string; width?: number },
  ): void;
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

let loading: Promise<GoogleId> | null = null;

/** Loads the GIS script once; rejects if it cannot be loaded (offline, blocked). */
export function loadGoogleIdentity(): Promise<GoogleId> {
  if (window.google?.accounts.id) return Promise.resolve(window.google.accounts.id);
  loading ??= new Promise<GoogleId>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = GIS_SRC;
    script.async = true;
    script.onload = () => {
      const id = window.google?.accounts.id;
      if (id) resolve(id);
      else reject(new Error("Google Identity Services did not initialise"));
    };
    script.onerror = () => {
      loading = null;
      reject(new Error("Google Identity Services could not be loaded"));
    };
    document.head.appendChild(script);
  });
  return loading;
}
