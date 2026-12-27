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

  it("derives new remaining immediately when reconnecting from 30s LOST to 100s ACTIVE", () => {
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
    expect(status).not.toHaveTextContent(/under one minute/i);
    expect(screen.getByRole("timer")).toHaveAccessibleName(/01:40 remaining/i);
  });

  it("shows cold fuse and calm copy when a call ends below 60 seconds while still disconnecting", () => {
    render(
      <AuctionTimer
        seconds={45}
        totalSeconds={240}
        running
        socketStatus="live"
        modeLabel="browser"
        callStatus="WON"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );

    expect(screen.getByText("cold")).toBeInTheDocument();
    expect(
      screen.queryByText(/is moving\. close the deal/i),
    ).not.toBeInTheDocument();
  });

  it("resets local countdown offset when call stops before next server tick", () => {
    const { rerender } = render(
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

    act(() => {
      vi.advanceTimersByTime(4_000);
    });
    expect(screen.getByRole("timer")).toHaveAccessibleName(/03:56 remaining/i);

    rerender(
      <AuctionTimer
        seconds={240}
        totalSeconds={240}
        running={false}
        socketStatus="standby"
        modeLabel="ended"
        callStatus="ACTIVE"
        npcCodename="Handler"
        rivalLabel="line two"
      />,
    );
    expect(screen.getByRole("timer")).toHaveAccessibleName(/04:00 remaining/i);
  });
});
