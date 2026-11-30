import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { I18nProvider } from "@/i18n";
import type { ApiClient, DomainScore, ResultResponse, Share } from "@/lib/api";

import { DomainBars } from "./DomainBars";
import { ResultView } from "./ResultView";
import { ShareSection } from "./ShareSection";

function wrap(ui: React.ReactNode) {
  return render(
    <I18nProvider>
      <ToastProvider>{ui}</ToastProvider>
    </I18nProvider>,
  );
}

const domains: DomainScore[] = [
  { domain: "grammar", label: "Dilbilgisi", n_items: 11, n_correct: 7, percent_correct: 63.6, theta: 0.4, se: 0.6, level: "B2", suppressed: false, position_pct: 56.7 },
  { domain: "reading", label: "Okuma", n_items: 3, n_correct: 2, percent_correct: 66.7, theta: null, se: null, level: null, suppressed: true, position_pct: null },
];

describe("DomainBars", () => {
  it("draws a bar for scored domains and says 'not enough questions' for suppressed ones", () => {
    const { container } = render(
      <DomainBars domains={domains} labels={{ notEnough: "Yeterli soru yok", correct: (c, n) => `${c}/${n}` }} />,
    );
    const grammar = container.querySelector('[data-domain="grammar"]') as HTMLElement;
    const reading = container.querySelector('[data-domain="reading"]') as HTMLElement;
    expect(within(grammar).getAllByText("B2")).toHaveLength(2); // the level badge and the scale tick
    expect(within(grammar).getByRole("img")).toHaveAccessibleName("Dilbilgisi: B2");
    expect(grammar.querySelector("i")?.getAttribute("style")).toContain("width: 56.7%");
    expect(reading.dataset.suppressed).toBe("true");
    expect(within(reading).getByText("Yeterli soru yok")).toBeInTheDocument();
    expect(reading.querySelector("i")).toBeNull(); // no bar is drawn for a guess
    expect(within(reading).getByRole("img")).toHaveAccessibleName("Okuma: Yeterli soru yok");
  });
});

const share: Share = { share_id: "a".repeat(38), created_at: "2026-11-30T10:00:00Z", verify_path: `/verify/${"a".repeat(38)}` };

describe("ShareSection", () => {
  it("needs consent, then offers copy, LinkedIn and revoke", async () => {
    const user = userEvent.setup();
    const client = { share: vi.fn(() => Promise.resolve(share)), revokeShare: vi.fn(() => Promise.resolve()) };
    wrap(<ShareSection client={client} token="tok" sessionId="s1" initial={null} />);

    await user.click(screen.getByRole("button", { name: /Sonucu paylaş/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/resmî sertifika değildir/)).toBeInTheDocument();
    const create = within(dialog).getByRole("button", { name: "Bağlantı oluştur" });
    expect(create).toBeDisabled();
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(create);
    expect(client.share).toHaveBeenCalledWith("tok", "s1");

    const link = await screen.findByRole("textbox", { name: "Paylaşım bağlantısı" });
    expect(link).toHaveValue(`${window.location.origin}/verify/${"a".repeat(38)}`);
    const linkedIn = screen.getByRole("link", { name: /LinkedIn/ });
    expect(linkedIn.getAttribute("href")).toBe(
      `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(`${window.location.origin}/verify/${"a".repeat(38)}`)}`,
    );
    expect(linkedIn).toHaveAttribute("rel", "noopener noreferrer");

    await user.click(screen.getByRole("button", { name: /Paylaşımı geri al/ }));
    expect(client.revokeShare).toHaveBeenCalledWith("tok", "s1");
    await waitFor(() => expect(screen.getByRole("button", { name: /Sonucu paylaş/ })).toBeInTheDocument());
  });

  it("cancelling the dialog shares nothing", async () => {
    const user = userEvent.setup();
    const client = { share: vi.fn(), revokeShare: vi.fn() };
    wrap(<ShareSection client={client} token="tok" sessionId="s1" initial={null} />);
    await user.click(screen.getByRole("button", { name: /Sonucu paylaş/ }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Vazgeç" }));
    expect(client.share).not.toHaveBeenCalled();
  });
});

function response(overrides: Partial<ResultResponse["result"] & object> = {}, effort?: ResultResponse["effort"]): ResultResponse {
  const probabilities = { A1: 0, A2: 0.02, B1: 0.44, B2: 0.5, C1: 0.04, C2: 0 };
  return {
    session_id: "s1",
    status: "completed",
    answered: 28,
    n_correct: 17,
    min_items: 10,
    time_spent_s: 600,
    has_result: true,
    result: {
      level: "B2",
      level_group: "Bağımsız Kullanıcı — Orta Üstü",
      theta: 0.05,
      se: 0.45,
      scaled_score: 51,
      level_probabilities: probabilities,
      borderline_with: "B1",
      complete: true,
      n_answered: 28,
      domain_scores: domains,
      scale: { position_pct: 50.8, se_low_pct: 43, se_high_pct: 58, cut_scores: [-2, -1, 0, 1, 2], levels: ["A1", "A2", "B1", "B2", "C1", "C2"] },
      ...overrides,
    },
    card: {
      lang: "tr",
      level: "B2",
      headline: "B2",
      scaled_score: "Ölçekli puan: 51 / 100",
      can_do: ["x"],
      confidence: ["Sonucunuz B1/B2 sınırına yakın.", "Olasılıklar", "θ = 0.05"],
      subskills: [],
      subskill_note: "note",
      strengths: [],
      focus: [],
      tags_note: "tags",
      action_plan: ["plan"],
      missed: [],
      notices: effort?.low_effort ? ["Düşük efor uyarısı: …"] : [],
      disclaimer: "disclaimer",
    },
    effort: effort ?? { mode: "off", n_responses: 28, n_rapid: 0, n_unknown: 0, share: 0, low_effort: false },
    errors: [
      {
        tag: "Prepositions",
        label: "Edatlar",
        n_items: 3,
        n_correct: 0,
        expected_correct: 1.9,
        residual: -0.63,
        advice: "advice",
        mistakes: [
          { item_id: "B1-CLZ-001", passage_title: null, question: "She lives ___ Rome.", chosen: "on", correct: "in", rationale: "'On' is for surfaces.", explanation: "e" },
        ],
      },
    ],
    share: null,
  };
}

describe("ResultView", () => {
  const client = { share: vi.fn(), revokeShare: vi.fn(), resultFile: vi.fn() } as unknown as ApiClient;

  it("shows the borderline state, the DNA bars and the error cards", () => {
    const { container } = wrap(<ResultView response={response()} token="tok" client={client} />);
    expect(screen.getByTestId("borderline")).toHaveTextContent("Sınırda: B1 / B2");
    expect(container.querySelector('[data-level="B2"]')?.getAttribute("data-highlight")).toBe("headline");
    expect(container.querySelector('[data-level="B1"]')?.getAttribute("data-highlight")).toBe("borderline");
    expect(screen.getByRole("heading", { name: "İngilizce DNA'nız" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "En sık 3 hata" })).toBeInTheDocument();
    expect(screen.getByText("'On' is for surfaces.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("puts the low-effort warning on top (once) when the result has one", () => {
    const effort = { mode: "flag" as const, n_responses: 28, n_rapid: 9, n_unknown: 0, share: 0.32, low_effort: true };
    wrap(<ResultView response={response({}, effort)} token="tok" client={client} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Düşük efor uyarısı");
    expect(alert).toHaveTextContent("%32");
    expect(screen.getAllByText(/Düşük efor uyarısı/)).toHaveLength(2); // banner title + its sentence, not the plan notice
  });
});
