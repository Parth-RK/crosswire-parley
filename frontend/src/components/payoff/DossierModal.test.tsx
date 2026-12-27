import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { VerifyIntelResult } from "../../types/broker";
import { DossierModal } from "./DossierModal";

function makeResult(difficulty: string, nextTier: string): VerifyIntelResult {
  return {
    similarity: 94.2,
    dossier: {
      chapter_id: "chapter_alpha",
      difficulty,
      duration_sec: 120,
      tactics_survived: ["MIRRORING"],
      top_vulnerability: "suspicion",
      next_tier: nextTier,
      call_status: "WON",
    },
  };
}

describe("DossierModal", () => {
  it("shows Replay HELL when next_tier equals difficulty", () => {
    const onEscalate = vi.fn();
    render(
      <DossierModal
        result={makeResult("HELL", "HELL")}
        tactics={{}}
        onClose={vi.fn()}
        onEscalate={onEscalate}
      />,
    );

    const replayBtn = screen.getByRole("button", { name: /replay hell/i });
    expect(replayBtn).toBeInTheDocument();
    fireEvent.click(replayBtn);
    expect(onEscalate).toHaveBeenCalledWith("HELL");
  });

  it("shows Escalate when next_tier differs from difficulty", () => {
    render(
      <DossierModal
        result={makeResult("MEDIUM", "HARD")}
        tactics={{}}
        onClose={vi.fn()}
        onEscalate={vi.fn()}
      />,
    );

    expect(
      screen.getByRole("button", { name: /escalate to hard/i }),
    ).toBeInTheDocument();
  });

  it("closes on Escape key and backdrop click, and traps Tab focus", () => {
    const onClose = vi.fn();
    render(
      <DossierModal
        result={makeResult("HELL", "HELL")}
        tactics={{}}
        onClose={onClose}
        onEscalate={vi.fn()}
      />,
    );

    const closeIconBtn = screen.getByRole("button", { name: "Close dossier" });
    const closeFooterBtn = screen.getByRole("button", {
      name: "Close Dossier",
    });

    // Initial focus lands on the close button; Shift+Tab wraps to the last button.
    expect(closeIconBtn).toHaveFocus();
    fireEvent.keyDown(window, { key: "Tab", shiftKey: true });
    expect(closeFooterBtn).toHaveFocus();
    fireEvent.keyDown(window, { key: "Tab" });
    expect(closeIconBtn).toHaveFocus();

    // Backdrop click closes; Escape closes.
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("preserves focus when parent rerenders with a new onClose reference", () => {
    const result = makeResult("MEDIUM", "HARD");
    const { rerender } = render(
      <DossierModal
        result={result}
        tactics={{}}
        onClose={vi.fn()}
        onEscalate={vi.fn()}
      />,
    );

    const escalateBtn = screen.getByRole("button", {
      name: /escalate to hard/i,
    });
    escalateBtn.focus();
    expect(escalateBtn).toHaveFocus();

    rerender(
      <DossierModal
        result={result}
        tactics={{}}
        onClose={vi.fn()}
        onEscalate={vi.fn()}
      />,
    );

    expect(escalateBtn).toHaveFocus();
  });

  it("renders narrative verdict, consequence stamp, epilogue, and next hook", () => {
    const result: VerifyIntelResult = {
      similarity: 96.4,
      dossier: {
        chapter_id: "the_broker",
        difficulty: "MEDIUM",
        duration_sec: 110,
        tactics_survived: ["CALIBRATED_QUESTION"],
        top_vulnerability: "none",
        next_tier: "HARD",
        call_status: "WON",
        case_code: "FILE 09 // MERIDIAN CLEARING",
        verdict_code: "TRACE // ZURICH SHELL",
        consequence_stamp: "FUNDS FROZEN — AUDIT REDIRECTED",
        epilogue: "Your team freezes the correspondent account before the sweep.",
        next_hook: "That only shows where the money landed.",
      },
    };
    render(
      <DossierModal
        result={result}
        tactics={{}}
        onClose={vi.fn()}
        onEscalate={vi.fn()}
      />,
    );

    expect(screen.getByText("TRACE // ZURICH SHELL")).toBeInTheDocument();
    expect(
      screen.getByText("FUNDS FROZEN — AUDIT REDIRECTED"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/correspondent account before the sweep/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/only shows where the money landed/i),
    ).toBeInTheDocument();
  });

  it("renders relationship trust delta and logged name badges", () => {
    render(
      <DossierModal
        result={makeResult("MEDIUM", "HARD")}
        tactics={{}}
        relationshipDelta={0.13}
        relationshipStageBefore="STRANGER"
        relationshipStageAfter="FAMILIAR"
        knownName="Nadia"
        nameRemembered={true}
        onClose={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/Trust: Unknown Caller → Known Contact \(\+13%\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Name Logged: Nadia/i)).toBeInTheDocument();
  });
});
