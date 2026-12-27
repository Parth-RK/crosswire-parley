import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { BrokerState } from "../../types/broker";
import { PostLossDebrief } from "./PostLossDebrief";

function makeLossState(overrides: Partial<BrokerState> = {}): BrokerState {
  return {
    event: "SESSION_ENDED",
    chapter_id: "chapter_alpha",
    call_sid: "CA999",
    turn_count: 6,
    time_limit_sec: 240,
    time_remaining_sec: 45,
    compliance: 0.42,
    suspicion: 1,
    patience: 0.4,
    leverage_exposed: 0.25,
    active_tactic: "COMMITMENT_TRAP",
    caller_lies_detected: 1,
    memory_flags: ["claimed_solo"],
    intel_released: false,
    call_status: "LOST_SUSPICION",
    last_intent: "bluff",
    last_tone: "defensive",
    last_delta: null,
    contradiction_detail: "Said solo then mentioned a partner.",
    evaluation_failed: false,
    ...overrides,
  };
}

describe("PostLossDebrief", () => {
  it("hides step-down on EASY and shows compliance gap and coaching", () => {
    const onRetry = vi.fn();
    render(
      <PostLossDebrief
        state={makeLossState()}
        difficulty="EASY"
        winThreshold={0.75}
        npcCodename="Handler"
        rivalLabel="line two"
        tactics={{}}
        busy={false}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText(/33% short/i)).toBeInTheDocument();
    expect(screen.getByText(/consistent story/i)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /step down/i }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /retry easy/i }));
    expect(onRetry).toHaveBeenCalledWith("EASY");
  });

  it("offers step-down on HELL and invokes onRetry with the selected tier", () => {
    const onRetry = vi.fn();
    render(
      <PostLossDebrief
        state={makeLossState({ call_status: "LOST_SOLD_TO_RIVAL" })}
        difficulty="HELL"
        winThreshold={0.95}
        npcCodename="Handler"
        rivalLabel="line two"
        tactics={{}}
        busy={false}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText(/53% short/i)).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /step down to hard/i }),
    );
    expect(onRetry).toHaveBeenCalledWith("HARD");
  });

  it("renders in-world loss fallout when provided", () => {
    render(
      <PostLossDebrief
        state={makeLossState({
          call_status: "LOST_SOLD_TO_RIVAL",
          loss_fallout: "Line two cleared the transfer while you stalled.",
        })}
        difficulty="MEDIUM"
        winThreshold={0.85}
        npcCodename="Handler"
        rivalLabel="line two"
        tactics={{}}
        busy={false}
        onRetry={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/line two cleared the transfer while you stalled/i),
    ).toBeInTheDocument();
  });

  it("renders relationship trust delta badge when present", () => {
    render(
      <PostLossDebrief
        state={makeLossState({
          relationship_stage: "FAMILIAR",
          relationship_stage_after: "SUSPECT",
          relationship_delta: -0.12,
        })}
        difficulty="MEDIUM"
        winThreshold={0.85}
        npcCodename="Handler"
        rivalLabel="line two"
        tactics={{}}
        busy={false}
        onRetry={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/Trust: Known Contact → Flagged \(-12%\)/i),
    ).toBeInTheDocument();
  });
});
