import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { BrokerState } from "../../types/broker";
import { DealDeskStrip } from "./DealDeskStrip";

function makeState(overrides: Partial<BrokerState> = {}): BrokerState {
  return {
    event: "STATE_UPDATE",
    chapter_id: "the_broker",
    call_sid: "CA-DEAL-UI",
    turn_count: 2,
    time_limit_sec: 240,
    time_remaining_sec: 180,
    compliance: 0.6,
    suspicion: 0.25,
    patience: 0.75,
    leverage_exposed: 0.1,
    active_tactic: "CALIBRATED_QUESTION",
    caller_lies_detected: 0,
    memory_flags: [],
    intel_released: false,
    call_status: "ACTIVE",
    last_intent: null,
    last_tone: null,
    last_delta: null,
    contradiction_detail: null,
    evaluation_failed: false,
    caller_budget_cap_usd: 460_000,
    broker_current_ask_usd: 480_000,
    rival_bid_band: "$220k–$260k",
    quoted_offer_usd: 340_000,
    committed_offer_usd: 340_000,
    escrow_staged_usd: 0,
    required_earnest_usd: 119_000,
    settlement_status: "TERMS_AGREED",
    effective_floor_met: true,
    ...overrides,
  };
}

describe("DealDeskStrip", () => {
  it("shows deal numbers, two-pillar pills, and triggers escrow staging", () => {
    const onStage = vi.fn();
    render(
      <DealDeskStrip
        state={makeState()}
        winThreshold={0.85}
        stagedPin={null}
        staging={false}
        error={null}
        onStageEscrow={onStage}
      />,
    );

    expect(screen.getByText("$460K")).toBeInTheDocument();
    expect(screen.getByText("$480K")).toBeInTheDocument();
    expect(screen.getByText("$220k–$260k")).toBeInTheDocument();
    expect(screen.getByText("Trust")).toBeInTheDocument();
    expect(screen.getByText("Escrow")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Stage Escrow/i }));
    expect(onStage).toHaveBeenCalledWith(119_000);
  });

  it("displays release PIN banner once escrow is staged", () => {
    render(
      <DealDeskStrip
        state={makeState({
          settlement_status: "ESCROW_STAGED",
          escrow_staged_usd: 119_000,
          escrow_ref_short: "UETR-7F2A",
        })}
        winThreshold={0.85}
        stagedPin="4829"
        staging={false}
        error={null}
        onStageEscrow={vi.fn()}
      />,
    );

    expect(screen.getByText(/ESCROW STAGED \(UETR-7F2A\)/i)).toBeInTheDocument();
    expect(screen.getByText("4829")).toBeInTheDocument();
    expect(screen.getByText("#4829#")).toBeInTheDocument();
  });
});
