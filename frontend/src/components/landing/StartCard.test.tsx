import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";
import { ApiError, type ApiClient, type Meta, type StartResult } from "@/lib/api";
import { GIS_SRC, type CredentialResponse } from "@/lib/google";
import { loadSession } from "@/lib/storage";

import { StartCard } from "./StartCard";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));

const CLIENT_ID = "123-abc.apps.googleusercontent.com";

function meta(googleClientId: string | null): Meta {
  return {
    test_length: 28,
    stage_sizes: [10, 10, 8],
    min_items_for_result: 10,
    languages: ["tr", "en"],
    default_language: "tr",
    fixed_mode_available: false,
    admin_enabled: false,
    session_idle_ttl_s: 7200,
    listening_enabled: false,
    max_audio_plays: 2,
    google_client_id: googleClientId,
  };
}

const started = { token: "tok", token_expires_at: "", resumed: false, session: { session_id: "s1" } } as unknown as StartResult;

function fakeClient(googleClientId: string | null = null) {
  const start = vi.fn().mockResolvedValue(started);
  const client = { meta: vi.fn().mockResolvedValue(meta(googleClientId)), start } as unknown as ApiClient;
  return { client, start };
}

function renderCard(client: ApiClient) {
  return render(
    <I18nProvider>
      <StartCard client={client} />
    </I18nProvider>,
  );
}

/** A stand-in for Google Identity Services that records the callback it is given. */
function installFakeGoogle() {
  let callback: ((response: CredentialResponse) => void) | null = null;
  const renderButton = vi.fn();
  window.google = {
    accounts: {
      id: {
        initialize: (config) => {
          callback = config.callback;
        },
        renderButton,
      },
    },
  };
  return { renderButton, signIn: (credential: string) => callback?.({ credential }) };
}

describe("StartCard", () => {
  beforeEach(() => push.mockReset());
  afterEach(() => {
    delete window.google;
    document.head.querySelectorAll(`script[src="${GIS_SRC}"]`).forEach((s) => s.remove());
  });

  it("starts without asking for anything, using one random browser id", async () => {
    const user = userEvent.setup();
    const { client, start } = fakeClient();
    const first = renderCard(client);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Teste başla/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/test"));
    const body = start.mock.calls[0]?.[0] as { device_id: string; google_credential?: string };
    expect(body.device_id).toMatch(/^[A-Za-z0-9_-]{22}$/);
    expect(body.google_credential).toBeUndefined();
    expect(loadSession()).toEqual({ token: "tok", sessionId: "s1" });

    // A later visit from the same browser reuses the stored id.
    first.unmount();
    renderCard(client);
    await user.click(screen.getByRole("button", { name: /Teste başla/ }));
    await waitFor(() => expect(start).toHaveBeenCalledTimes(2));
    expect((start.mock.calls[1]?.[0] as { device_id: string }).device_id).toBe(body.device_id);
    expect(screen.queryByTestId("google-signin")).not.toBeInTheDocument();
  });

  it("loads Google only on request and starts with the credential", async () => {
    const user = userEvent.setup();
    const { client, start } = fakeClient(CLIENT_ID);
    renderCard(client);
    const button = await screen.findByRole("button", { name: /Google ile devam et/ });
    expect(document.head.querySelector(`script[src="${GIS_SRC}"]`)).toBeNull();

    const google = installFakeGoogle();
    await user.click(button);
    await waitFor(() => expect(google.renderButton).toHaveBeenCalledTimes(1));
    google.signIn("google-id-token");
    await waitFor(() => expect(push).toHaveBeenCalledWith("/test"));
    expect(start).toHaveBeenCalledWith(expect.objectContaining({ google_credential: "google-id-token" }));
    expect(start.mock.calls[0]?.[0]).not.toHaveProperty("device_id");
  });

  it("resumes a signed-in user's unfinished test with the same credential", async () => {
    const user = userEvent.setup();
    const { client, start } = fakeClient(CLIENT_ID);
    start.mockRejectedValueOnce(
      new ApiError({ status: 409, code: "resumable-session-exists", answered: 7, length: 28, can_resume: true }),
    );
    renderCard(client);
    const google = installFakeGoogle();
    await user.click(await screen.findByRole("button", { name: /Google ile devam et/ }));
    await waitFor(() => expect(google.renderButton).toHaveBeenCalled());
    google.signIn("cred");

    await user.click(await screen.findByRole("button", { name: /Kaldığım yerden devam et/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/test"));
    expect(start).toHaveBeenLastCalledWith(expect.objectContaining({ google_credential: "cred", resume: true }));
  });

  it("explains when Google cannot be loaded, and the plain start still works", async () => {
    const user = userEvent.setup();
    const { client } = fakeClient(CLIENT_ID);
    renderCard(client);
    await user.click(await screen.findByRole("button", { name: /Google ile devam et/ }));
    const script = document.head.querySelector(`script[src="${GIS_SRC}"]`);
    expect(script).not.toBeNull();
    fireEvent.error(script as Element);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Google girişine şu anda ulaşılamıyor/);
    await user.click(screen.getByRole("button", { name: /Teste başla/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/test"));
  });

  it("maps a rejected Google credential to a clear message", async () => {
    const user = userEvent.setup();
    const { client, start } = fakeClient(CLIENT_ID);
    start.mockRejectedValueOnce(new ApiError({ status: 401, code: "invalid-credential" }));
    renderCard(client);
    const google = installFakeGoogle();
    await user.click(await screen.findByRole("button", { name: /Google ile devam et/ }));
    await waitFor(() => expect(google.renderButton).toHaveBeenCalled());
    google.signIn("bad");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Google ile giriş doğrulanamadı/);
  });
});
