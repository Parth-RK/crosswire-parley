import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CallerMemoryResponse } from "../../types/broker";
import { IdentityMemoryPanel } from "./IdentityMemoryPanel";

const KNOWN_MEMORY: CallerMemoryResponse = {
  caller_id: "browser-1111-2222",
  chapter_id: "the_broker",
  story_id: "meridian_clearing",
  is_custom_story: false,
  known_name: "Nadia",
  alias_count: 0,
  relationship_stage: "FAMILIAR",
  relationship_label: "Known Contact",
  relationship_score: 0.44,
  total_calls: 3,
  total_attempts: 3,
  wins: 1,
  last_outcome: "WON",
  last_call_ended_at: "2026-06-14T18:22:10+00:00",
  last_verdict_code: "TRACE // ZURICH SHELL",
  has_unverified_last_lead: false,
  can_reset: true,
};

afterEach(() => {
  vi.useRealTimers();
});

describe("IdentityMemoryPanel", () => {
  it("renders unknown caller record when memory is null", () => {
    render(
      <IdentityMemoryPanel
        callerId="browser-abc"
        npcCodename="The Broker"
        memory={null}
        isCustomStory={false}
        busy={false}
        onRotate={vi.fn().mockResolvedValue("browser-xyz")}
      />,
    );

    expect(
      screen.getByText(/UNKNOWN CALLER · NO PRIOR RECORD/i),
    ).toBeInTheDocument();
  });

  it("renders known caller readout and custom read-only indicator", () => {
    render(
      <IdentityMemoryPanel
        callerId="browser-1111-2222"
        npcCodename="The Broker"
        memory={KNOWN_MEMORY}
        isCustomStory={true}
        busy={false}
        onRotate={vi.fn().mockResolvedValue("browser-xyz")}
      />,
    );

    expect(
      screen.getByText(/NADIA · KNOWN CONTACT · 3 CALLS · 1 WIN/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/read-only on custom case/i),
    ).toBeInTheDocument();
  });

  it("requires 2-step confirm when an unverified win is pending", async () => {
    vi.useFakeTimers();
    const onRotate = vi.fn().mockResolvedValue("browser-9f3a-c412");
    render(
      <IdentityMemoryPanel
        callerId="browser-1111-2222"
        npcCodename="The Broker"
        memory={{
          ...KNOWN_MEMORY,
          has_unverified_last_lead: true,
          last_verdict_code: null,
        }}
        isCustomStory={false}
        busy={false}
        onRotate={onRotate}
      />,
    );

    expect(
      screen.getByText(/Pending decrypt from last call/i),
    ).toBeInTheDocument();

    const firstBtn = screen.getByRole("button", { name: /new identity/i });
    fireEvent.click(firstBtn);
    expect(onRotate).not.toHaveBeenCalled();

    const confirmBtn = screen.getByRole("button", { name: /confirm burner/i });
    await act(async () => {
      fireEvent.click(confirmBtn);
      await Promise.resolve();
      vi.advanceTimersByTime(400);
    });

    expect(onRotate).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent(
      /New burner identity issued/i,
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      /archived in SQLite/i,
    );
  });
});
