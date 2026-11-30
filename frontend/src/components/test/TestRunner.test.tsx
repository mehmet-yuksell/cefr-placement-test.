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
const ENDS = [2, 4, 6];

type Mode = "adaptive" | "linear";

/** The server's view: a linear form serves everything; adaptive serves every part up to the first incomplete one. */
function session(answered: number[], overrides: Partial<Session> = {}, mode: Mode = "adaptive"): Session {
  const done = new Set(answered);
  const firstOpen = ENDS.find((end) => Array.from({ length: end }, (_, p) => p).some((p) => !done.has(p))) ?? LENGTH;
  const servedTo = mode === "linear" ? LENGTH : firstOpen;
  const positions = Array.from({ length: servedTo }, (_, p) => ({
    position: p,
    item_id: `I${p}`,
    stage: Math.floor(p / 2) + 1,
    answered: done.has(p),
    editable: true,
  }));
  const current = positions.find((p) => !p.answered)?.position ?? null;
  return {
    session_id: "s1",
    attempt_no: 1,
    mode,
    status: "in_progress",
    version: done.size,
    length: LENGTH,
    stage_sizes: SIZES,
    answered: done.size,
    current_position: current,
    current_item_id: current === null ? null : `I${current}`,
    current_stage: Math.floor((servedTo - 1) / 2) + 1,
    positions,
    time_spent_s: 0,
    started_at: "2026-11-05T09:00:00Z",
    idle_expires_at: "2026-11-05T11:00:00Z",
    ready_to_finish: current === null && servedTo === LENGTH,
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
    is_current: false,
    has_audio: itemId === "I3",
    max_plays: itemId === "I3" ? 2 : null,
    plays_used: itemId === "I3" ? 0 : null,
  };
}

function fakeClient(answeredAtStart: number[], mode: Mode = "adaptive") {
  const answered = [...answeredAtStart];
  const stored: Record<string, string> = Object.fromEntries(answered.map((p) => [`I${p}`, `I${p}-one`]));
  let state = session(answered, {}, mode);
  const answer = vi.fn((_token: string, body: { position: number; item_id: string; option_id: string }) => {
    stored[body.item_id] = body.option_id;
    if (!answered.includes(body.position)) answered.push(body.position);
    const next = session(answered, {}, mode);
    const opened = next.positions.length > state.positions.length;
    state = opened ? { ...next, stage_completed: Math.floor(body.position / 2) + 1 } : next;
    return Promise.resolve(state);
  });
  const finish = vi.fn((_token: string, abandon: boolean) =>
    Promise.resolve({ ...state, status: abandon ? "abandoned" : "completed", finished: true }),
  );
  const client = {
    session: vi.fn(() => Promise.resolve(state)),
    question: vi.fn((_token: string, itemId: string) => Promise.resolve(question(itemId, stored[itemId] ?? null))),
    answer,
    finish,
    audio: vi.fn(() => Promise.resolve(new Blob(["RIFF"]))),
  } as unknown as ApiClient;
  return { client, answer, finish };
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
    saveSession({ token: "tok", sessionId: "s1" });
  });

  it("in the linear form, jumps straight to the last question and back to the second", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient([], "linear");
    renderRunner(client);
    await screen.findByText(/Stem of I0/);
    const nav = screen.getByRole("navigation");
    expect(within(nav).getAllByRole("button").every((box) => !box.hasAttribute("disabled"))).toBe(true);
    expect(screen.queryByText("Isınma")).not.toBeInTheDocument(); // a linear form has no parts

    await user.click(within(nav).getByRole("button", { name: /Soru 6:/ }));
    expect(await screen.findByText(/Stem of I5/)).toBeInTheDocument();
    await choose(user, "two");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 5 })));
    expect(await screen.findByText(/Stem of I0/)).toBeInTheDocument(); // the first unanswered one

    await user.click(within(nav).getByRole("button", { name: /Soru 2:/ }));
    expect(await screen.findByText(/Stem of I1/)).toBeInTheDocument();
  });

  it("answers a part in any order, skips, and opens the next part without asking", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient([]);
    renderRunner(client);
    await screen.findByText(/Stem of I0/);

    await user.click(screen.getByRole("button", { name: /İleri/ })); // skip: nothing is sent
    expect(await screen.findByText(/Stem of I1/)).toBeInTheDocument();
    expect(answer).not.toHaveBeenCalled();

    await choose(user, "two");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 1 })));
    expect(await screen.findByText(/Stem of I0/)).toBeInTheDocument(); // back to the skipped question

    await choose(user, "one");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    expect(await screen.findByText(/Stem of I2/)).toBeInTheDocument(); // the part that just opened
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    const nav = screen.getByRole("navigation");
    expect(within(nav).getByRole("button", { name: /Soru 1:/ })).toBeEnabled();
    expect(within(nav).getByRole("button", { name: /Soru 4:/ })).toBeEnabled();
    expect(within(nav).getByRole("button", { name: /Soru 5:/ })).toBeDisabled(); // a later part
    expect(within(nav).getByRole("button", { name: /Soru 3:/ })).toHaveAttribute("aria-current", "step");
  });

  it("goes back to an earlier part and changes its answer", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient([0, 1, 2]);
    renderRunner(client);
    await screen.findByText(/Stem of I3/);

    await user.click(within(screen.getByRole("navigation")).getByRole("button", { name: /Soru 1:/ }));
    expect(await screen.findByText(/Stem of I0/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /one/ })).toBeChecked();
    expect(screen.getByRole("button", { name: /Geri/ })).toBeDisabled(); // the very first question

    await choose(user, "three");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() =>
      expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 0, option_id: "I0-three" })),
    );
    expect(await screen.findByText(/Stem of I1/)).toBeInTheDocument();
  });

  it("shows a way home when this browser has no test", async () => {
    window.localStorage.clear();
    const { client } = fakeClient([]);
    renderRunner(client);
    expect(await screen.findByRole("alert")).toHaveTextContent(/bulunamadı/);
    expect(screen.getByRole("link", { name: /Ana sayfa/ })).toHaveAttribute("href", "/");
  });

  it("reports an expired session", async () => {
    const { client } = fakeClient([]);
    (client.session as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new ApiError({ status: 410, code: "session-expired" }));
    renderRunner(client);
    expect(await screen.findByRole("alert")).toHaveTextContent(/kapandı/);
  });

  it("selects with 1-4, A-D and 5, goes next with Enter and back with Backspace or Shift+Left", async () => {
    const user = userEvent.setup();
    const { client, answer } = fakeClient([0, 1]);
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

  it("offers to finish once every question is answered; reviewing keeps answers editable", async () => {
    const user = userEvent.setup();
    const { client, answer, finish } = fakeClient([0, 1, 2, 3, 4]);
    renderRunner(client);
    await screen.findByText(/Stem of I5/);
    await user.keyboard("1");
    await user.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog");
    expect(answer).toHaveBeenCalledTimes(1);
    await user.keyboard("2"); // shortcuts pause while the dialog is open
    await user.keyboard("{Backspace}");
    expect(answer).toHaveBeenCalledTimes(1);

    await user.click(within(dialog).getByRole("button", { name: /Gözden geçir/ }));
    await user.click(within(screen.getByRole("navigation")).getByRole("button", { name: /Soru 1:/ }));
    await choose(user, "four");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ position: 0, option_id: "I0-four" })));

    await user.click(await screen.findByRole("button", { name: /^Testi bitir$/ }));
    const confirm = await screen.findByRole("dialog");
    await user.click(within(confirm).getByRole("button", { name: /Testi bitir/ }));
    await waitFor(() => expect(finish).toHaveBeenCalledWith("tok", false));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/result/s1"));
  });

  it("sends the number of plays with the answer to a listening item", async () => {
    const user = userEvent.setup();
    URL.createObjectURL = vi.fn(() => "blob:clip");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    const { client, answer } = fakeClient([0, 1, 2]);
    renderRunner(client);
    const play = await screen.findByRole("button", { name: /Kaydı dinle/ });
    await waitFor(() => expect(play).toBeEnabled());
    await user.click(play);
    await choose(user, "four");
    await user.click(screen.getByRole("button", { name: /İleri/ }));
    await waitFor(() => expect(answer).toHaveBeenLastCalledWith("tok", expect.objectContaining({ item_id: "I3", play_count: 1 })));
  });
});
