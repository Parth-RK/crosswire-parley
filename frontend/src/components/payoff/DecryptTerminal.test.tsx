import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DecryptTerminal } from "./DecryptTerminal";

afterEach(() => {
  vi.restoreAllMocks();
});

const baseProps = {
  callerId: "caller-1",
  chapterId: "chapter_alpha",
  artifactLabel: "Decrypt Intel",
  matchThreshold: 85,
  npcCodename: "Handler",
  onVerified: vi.fn(),
};

describe("DecryptTerminal", () => {
  it("stays locked when unlocked is false", () => {
    render(<DecryptTerminal {...baseProps} unlocked={false} />);
    expect(screen.getByText(/terminal locked/i)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("unlocks on reload with previously verified hint and calls onVerified", async () => {
    const onVerified = vi.fn();
    const dossier = {
      chapter_id: "chapter_alpha",
      difficulty: "MEDIUM",
      duration_sec: 95,
      tactics_survived: ["MIRRORING"],
      top_vulnerability: "suspicion",
      next_tier: "HARD",
      call_status: "WON",
    };

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          verified: true,
          similarity: 96.5,
          dossier,
        }),
      }),
    );

    const onReopenDossier = vi.fn();
    render(
      <DecryptTerminal
        {...baseProps}
        unlocked
        alreadyVerified
        verdictCode="TRACE // ZURICH SHELL"
        onReopenDossier={onReopenDossier}
        onVerified={onVerified}
      />,
    );

    expect(
      screen.getByText(/session previously verified/i),
    ).toBeInTheDocument();

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "the package moves at dawn" } });
    fireEvent.click(screen.getByRole("button", { name: /decrypt/i }));

    await waitFor(() => {
      expect(onVerified).toHaveBeenCalledWith({
        dossier,
        similarity: 96.5,
      });
    });
    expect(screen.getByText(/intel verified/i)).toBeInTheDocument();
    expect(screen.getByText(/TRACE \/\/ ZURICH SHELL/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /open dossier/i }));
    expect(onReopenDossier).toHaveBeenCalledTimes(1);
  });

  it("does not call onVerified when backend rejects submission", async () => {
    const onVerified = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          verified: false,
          similarity: 42.0,
          dossier: null,
        }),
      }),
    );

    render(
      <DecryptTerminal {...baseProps} unlocked onVerified={onVerified} />,
    );

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "wrong phrase" },
    });
    fireEvent.click(screen.getByRole("button", { name: /decrypt/i }));

    await waitFor(() => {
      expect(screen.getByText(/intel rejected/i)).toBeInTheDocument();
    });
    expect(onVerified).not.toHaveBeenCalled();
  });
});
