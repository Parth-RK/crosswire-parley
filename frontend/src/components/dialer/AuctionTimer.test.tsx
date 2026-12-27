import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuctionTimer } from "./AuctionTimer";

describe("AuctionTimer", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("ignores stale terminal state on reconnect and announces thresholds for the new call", () => {
    const { rerender } = render(
      <AuctionTimer
        seconds={30}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="LOST_SOLD_TO_RIVAL"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("");

    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(screen.getByRole("timer")).toHaveAccessibleName(/00:30 remaining/i);

    rerender(
      <AuctionTimer
        seconds={240}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(status).toHaveTextContent("");

    rerender(
      <AuctionTimer
        seconds={110}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(status).toHaveTextContent(/under two minutes remaining/i);

    rerender(
      <AuctionTimer
        seconds={55}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(status).toHaveTextContent(/under one minute remaining/i);
  });

  it("resets warning latches when a fresh call starts above two minutes", () => {
    const { rerender } = render(
      <AuctionTimer
        seconds={50}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent(/under one minute remaining/i);

    rerender(
      <AuctionTimer
        seconds={240}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(status).toHaveTextContent("");

    rerender(
      <AuctionTimer
        seconds={100}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(status).toHaveTextContent(/under two minutes remaining/i);
  });
});
