import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { I18nProvider } from "@/i18n";
import { ApiError, type ApiClient, type Question, type Session } from "@/lib/api";
import { saveSession } from "@/lib/storage";

import { TestRunner } from "./TestRunner";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));

const LENGTH = 6;
const SIZES = [2, 2, 2];

function session(answered: number, overrides: Partial<Session> = {}): Session {
  const stageEnds = [2, 4, 6];
  const stageIndex = stageEnds.findIndex((end) => answered < end);
  const editableFrom = stageIndex <= 0 ? 0 : (stageEnds[stageIndex - 1] ?? 0);
  return {
    session_id: "s1",
    attempt_no: 1,
    mode: "adaptive",
    status: "in_progress",
    version: answered,
    length: LENGTH,
    stage_sizes: SIZES,
    answered,
    current_position: answered,
    current_item_id: `I${answered}`,
    current_stage: stageIndex + 1,
    editable_from: editableFrom,
    editable_to: answered,
    positions: Array.from({ length: answered + 1 }, (_, p) => ({
      position: p,
      item_id: `I${p}`,
      stage: Math.floor(p / 2) + 1,
      answered: p < answered,
      editable: p >= editableFrom && p < answered,
    })),
    time_spent_s: 0,
    started_at: "2026-11-05T09:00:00Z",
    idle_expires_at: "2026-11-05T11:00:00Z",
    finished: false,
    stage_completed: null,
    ...overrides,
  };
}

function question(itemId: string, selected: string | null = null): Question {
  const position = Number(itemId.slice(1));
  return {
    item_id: itemId,
    position,
    stage: Math.floor(position / 2) + 1,
    type: "cloze",
    instruction: "Choose the best option.",
    stem: [{ kind: "text", text: `Stem of ${itemId} ` }, { kind: "gap", text: "" }],
    passage: null,
    options: ["one", "two", "three", "four"].map((text) => ({ id: `${itemId}-${text}`, text })),
    unsure_option_id: "unsure",
    selected_option_id: selected,
    editable: true,
    is_current: true,
    has_audio: itemId === "I3",
    max_plays: itemId === "I3" ? 2 : null,
    plays_used: itemId === "I3" ? 0 : null,
  };
}

function fakeClient(initial: Session) {
  let state = initial;
  const stored: Record<string, string> = {};
  const answer = vi.fn((_token: string, body: { position: number; item_id: string; option_id: string; confirm_stage_end?: boolean }) => {
    const endsStage = [2, 4, 6].includes(body.position + 1) && body.position === state.answered;
    if (endsStage && !body.confirm_stage_end) {
      return Promise.reject(
        new ApiError({ status: 409, code: "stage-confirmation-required", first_position: 0, last_position: body.position, ends_test: false }),
      );
    }
    stored[body.item_id] = body.option_id;
    if (body.position === state.answered) {
      const next = state.answered + 1;
      state = session(next, endsStage ? { stage_completed: Math.ceil(next / 2) } : {});
    }
    return Promise.resolve(state);
  });
  const client = {
    session: vi.fn(() => Promise.resolve(state)),
    question: vi.fn((_token: string, itemId: string) => Promise.resolve(question(itemId, stored[itemId] ?? null))),
    answer,
    finish: vi.fn(() => Promise.resolve({ ...state, status: "abandoned", finished: true })),
    audio: vi.fn(() => Promise.resolve(new Blob(["RIFF"]))),
  } as unknown as ApiClient;
  return { client, answer };
}

function renderRunner(client: ApiClient) {
  return render(
    <I18nProvider>
      <ToastProvider>
        <TestRunner client={client} />
      </ToastProvider>
    </I18nProvider>,
  );
}

async function choose(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.click(await screen.findByRole("radio", { name: new RegExp(text) }));
}

describe("TestRunner", () => {
  beforeEach(() => {
    push.mockReset();
    saveSession({ token: "tok", sessionId: "s1", email: "a@b.co" });
  });

  it("asks for confirmation before ending a part, then locks it", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient(session(0));
    renderRunner(client);

    await choose(user, "one");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() => expect(answer).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Stem of I1/)).toBeInTheDocument();

    await choose(user, "two");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    const dialog = await screen.findByRole("dialog");
    expect(answer).toHaveBeenCalledTimes(1); // the client asks before sending
    await user.click(within(dialog).getByRole("button", { name: /Bölümü bitir/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 1, confirm_stage_end: true })));

    const nav = await screen.findByRole("navigation");
    await waitFor(() => expect(within(nav).getByRole("button", { name: /Soru 1:/ })).toBeDisabled());
    expect(within(nav).getByRole("button", { name: /Soru 3:/ })).toHaveAttribute("aria-current", "step");
    expect(within(nav).getByRole("button", { name: /Soru 5:/ })).toBeDisabled();
  });

  it("goes back within a part, keeps the stored choice and sends a change", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient(session(2));
    renderRunner(client);

    await choose(user, "one");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await screen.findByText(/Stem of I3/);
    await user.click(screen.getByRole("button", { name: /Geri/ }));
    expect(await screen.findByText(/Stem of I2/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /one/ })).toBeChecked();
    expect(screen.getByRole("button", { name: /Geri/ })).toBeDisabled(); // position 1 belongs to the locked part

    await choose(user, "three");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() =>
      expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 2, option_id: "I2-three" })),
    );
    expect(await screen.findByText(/Stem of I3/)).toBeInTheDocument();
  });

  it("shows a way home when this browser has no test", async () => {
    window.localStorage.clear();
    const { client } = fakeClient(session(0));
    renderRunner(client);
    expect(await screen.findByRole("alert")).toHaveTextContent(/bulunamadı/);
    expect(screen.getByRole("link", { name: /Ana sayfa/ })).toHaveAttribute("href", "/");
  });

  it("reports an expired session", async () => {
    const { client } = fakeClient(session(0));
    (client.session as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new ApiError({ status: 410, code: "session-expired" }));
    renderRunner(client);
    expect(await screen.findByRole("alert")).toHaveTextContent(/kapandı/);
  });

  it("selects with 1-4, A-D and 5, goes next with Enter and back with Backspace or Shift+Left", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient(session(2));
    renderRunner(client);
    await screen.findByText(/Stem of I2/);

    await user.keyboard("3");
    expect(screen.getByRole("radio", { name: /three/ })).toBeChecked();
    await user.keyboard("b");
    expect(screen.getByRole("radio", { name: /two/ })).toBeChecked();
    await user.keyboard("5");
    expect(screen.getByRole("radio", { name: /Emin değilim/ })).toBeChecked();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 2, option_id: "unsure" })));
    await screen.findByText(/Stem of I3/);

    await user.keyboard("{Backspace}");
    expect(await screen.findByText(/Stem of I2/)).toBeInTheDocument();
    await user.keyboard("{Enter}"); // unchanged answer: just moves on, nothing is sent
    await screen.findByText(/Stem of I3/);
    expect(answer).toHaveBeenCalledTimes(1);
    await user.keyboard("{Shift>}{ArrowLeft}{/Shift}");
    expect(await screen.findByText(/Stem of I2/)).toBeInTheDocument();
  });

  it("Enter at a part end opens the confirmation instead of skipping it, and shortcuts pause while it is open", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient(session(1));
    renderRunner(client);
    await screen.findByText(/Stem of I1/);
    await user.keyboard("1");
    await user.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog");
    expect(answer).not.toHaveBeenCalled();
    await user.keyboard("2"); // ignored while the dialog is open
    await user.keyboard("{Backspace}");
    expect(answer).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: /Bölümü bitir/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 1, option_id: "I1-one", confirm_stage_end: true })));
  });

  it("sends the number of plays with the answer to a listening item", async () => {
    const user = userEvent.setup();
    URL.createObjectURL = vi.fn(() => "blob:clip");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    const { client, answer } = fakeClient(session(3));
    renderRunner(client);
    const play = await screen.findByRole("button", { name: /Kaydı dinle/ });
    await waitFor(() => expect(play).toBeEnabled());
    await user.click(play);
    await choose(user, "four");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /Bölümü bitir/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ item_id: "I3", play_count: 1 })));
  });
});
