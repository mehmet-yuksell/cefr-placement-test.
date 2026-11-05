import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { formatClock, useElapsed } from "./useElapsed";

let clock = 0;
const now = () => clock;

function Probe({ base }: { base: number }) {
  return <span data-testid="t">{useElapsed(base, true, now)}</span>;
}

describe("useElapsed", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    clock = 0;
  });
  afterEach(() => vi.useRealTimers());

  it("follows the monotonic clock, not the number of timer ticks", () => {
    render(<Probe base={30} />);
    expect(screen.getByTestId("t").textContent).toBe("30");
    // The tab was throttled: only one tick fired, but 95 s passed.
    clock = 95_000;
    act(() => {
      vi.advanceTimersByTime(1100);
    });
    expect(screen.getByTestId("t").textContent).toBe("125");
  });

  it("re-anchors when the server reports a new base", () => {
    const { rerender } = render(<Probe base={10} />);
    clock = 5_000;
    rerender(<Probe base={100} />);
    expect(screen.getByTestId("t").textContent).toBe("100");
  });

  it("formats minutes and seconds", () => {
    expect(formatClock(0)).toBe("00:00");
    expect(formatClock(605.9)).toBe("10:05");
  });
});
