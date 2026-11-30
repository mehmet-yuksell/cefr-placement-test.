import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";

import { AudioPlayer } from "./AudioPlayer";

const client = { audio: vi.fn(() => Promise.resolve(new Blob(["RIFF"], { type: "audio/wav" }))) };

function Harness({ initial = 0, onPlay }: { initial?: number; onPlay: (n: number) => void }) {
  const [plays, setPlays] = useState(initial);
  return (
    <I18nProvider>
      <AudioPlayer
        client={client}
        token="tok"
        itemId="B1-LST-001"
        maxPlays={2}
        plays={plays}
        onPlay={(n) => {
          setPlays(n);
          onPlay(n);
        }}
      />
    </I18nProvider>
  );
}

describe("AudioPlayer", () => {
  beforeEach(() => {
    client.audio.mockClear();
    URL.createObjectURL = vi.fn(() => "blob:clip");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
  });

  it("allows at most two plays and reports each one", async () => {
    const user = userEvent.setup();
    const onPlay = vi.fn();
    const { container } = render(<Harness onPlay={onPlay} />);
    const audio = container.querySelector("audio") as HTMLAudioElement;
    expect(audio.hasAttribute("controls")).toBe(false); // no seek bar, no speed menu

    const button = await screen.findByRole("button", { name: /Kaydı dinle/ });
    await waitFor(() => expect(button).toBeEnabled());
    expect(screen.getByText("Kalan dinleme hakkı: 2")).toBeInTheDocument();
    await user.click(button);
    expect(onPlay).toHaveBeenLastCalledWith(1);
    expect(screen.getByRole("button", { name: /Çalıyor/ })).toBeDisabled(); // no restart while playing
    act(() => {
      fireEvent.ended(audio);
    });

    await user.click(screen.getByRole("button", { name: /Bir kez daha dinle/ }));
    expect(onPlay).toHaveBeenLastCalledWith(2);
    act(() => {
      fireEvent.ended(audio);
    });
    expect(screen.getByText("Dinleme hakkınız bitti.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Bir kez daha dinle/ })).toBeDisabled();
    expect(onPlay).toHaveBeenCalledTimes(2);
  });

  it("starts disabled when the plays are already used and resets speed changes", async () => {
    const { container } = render(<Harness initial={2} onPlay={vi.fn()} />);
    await waitFor(() => expect(client.audio).toHaveBeenCalledWith("tok", "B1-LST-001"));
    expect(screen.getByRole("button", { name: /Bir kez daha dinle/ })).toBeDisabled();
    const audio = container.querySelector("audio") as HTMLAudioElement;
    audio.playbackRate = 2;
    fireEvent(audio, new Event("ratechange"));
    expect(audio.playbackRate).toBe(1);
    expect(screen.getByRole("region", { name: "Ses kaydı" })).toBeInTheDocument();
  });
});
