import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useBrokerSocket } from "./useBrokerSocket";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  url: string;
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  close = vi.fn();

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  emitOpen() {
    this.onopen?.();
  }

  emitMessage(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) } as MessageEvent<string>);
  }

  emitClose(code: number) {
    this.onclose?.({ code } as CloseEvent);
  }
}

describe("useBrokerSocket", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("stays in standby without opening a socket when uiToken is null", () => {
    const { result } = renderHook(() => useBrokerSocket("caller-1", null));

    expect(result.current.status).toBe("standby");
    expect(result.current.authError).toBeNull();
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it("stops retrying and reports auth-error on close code 1008", () => {
    const { result } = renderHook(() =>
      useBrokerSocket("caller-1", "tok-expired"),
    );

    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.instances[0].url).toContain("token=tok-expired");

    act(() => {
      FakeWebSocket.instances[0].emitClose(1008);
    });

    expect(result.current.status).toBe("auth-error");
    expect(result.current.authError).toMatch(/rejected or expired/i);
    expect(result.current.reconnectCount).toBe(0);

    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("tracks timestamps and evaluating state across caller turn and STATE_UPDATE", () => {
    const { result } = renderHook(() => useBrokerSocket("caller-1", "tok-ok"));
    const ws = FakeWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
    });
    expect(result.current.status).toBe("live");

    act(() => {
      ws.emitMessage({
        event: "TRANSCRIPT",
        role: "caller",
        text: "I have the clearance code.",
      });
    });

    expect(result.current.isEvaluating).toBe(true);
    expect(result.current.transcript).toHaveLength(1);
    expect(typeof result.current.transcript[0].timestamp).toBe("number");

    act(() => {
      ws.emitMessage({
        event: "STATE_UPDATE",
        chapter_id: "chapter_alpha",
        call_sid: "CA123",
        turn_count: 1,
        time_limit_sec: 240,
        time_remaining_sec: 230,
        compliance: 0.35,
        suspicion: 0.25,
        patience: 0.8,
        leverage_exposed: 0.1,
        active_tactic: "MIRRORING",
        caller_lies_detected: 0,
        memory_flags: [],
        intel_released: false,
        call_status: "ACTIVE",
        last_intent: "leverage",
        last_tone: "calm",
        last_delta: {
          compliance: 0.15,
          suspicion: -0.05,
          patience: 0,
          leverage_exposed: 0.1,
        },
        contradiction_detail: null,
        evaluation_failed: false,
      });
    });

    expect(result.current.isEvaluating).toBe(false);
    expect(result.current.state?.turn_count).toBe(1);
  });

  it("keeps isEvaluating true when fast NPC reply arrives before STATE_UPDATE and clears lastActivityAt on token drop", () => {
    const { result, rerender } = renderHook(
      ({ token }: { token: string | null }) =>
        useBrokerSocket("caller-1", token),
      { initialProps: { token: "tok-ok" as string | null } },
    );
    const ws = FakeWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage({
        event: "TRANSCRIPT",
        role: "caller",
        text: "Wire the file now.",
      });
    });
    expect(result.current.isEvaluating).toBe(true);
    expect(result.current.lastActivityAt).not.toBeNull();

    const activityAfterCaller = result.current.lastActivityAt;
    act(() => {
      vi.advanceTimersByTime(5_000);
      ws.emitMessage({
        event: "TRANSCRIPT",
        role: "npc",
        text: "Why should I?",
      });
    });
    expect(result.current.isEvaluating).toBe(true);
    // NPC reply (including idle warnings) must not reset the caller idle clock.
    expect(result.current.lastActivityAt).toBe(activityAfterCaller);

    rerender({ token: null });
    expect(result.current.status).toBe("standby");
    expect(result.current.isEvaluating).toBe(false);
    expect(result.current.lastActivityAt).toBeNull();
  });

  it("ignores timer ticks with unchanged state and clears isEvaluating via timeout fallback on zero-delta turns", () => {
    const baseState = {
      event: "STATE_UPDATE",
      chapter_id: "chapter_alpha",
      call_sid: "CA123",
      turn_count: 1,
      time_limit_sec: 240,
      time_remaining_sec: 55,
      compliance: 0.35,
      suspicion: 0.25,
      patience: 0.8,
      leverage_exposed: 0.1,
      active_tactic: "MIRRORING",
      caller_lies_detected: 0,
      memory_flags: [],
      intel_released: false,
      call_status: "ACTIVE",
      last_intent: "leverage",
      last_tone: "calm",
      last_delta: null,
      contradiction_detail: null,
      evaluation_failed: false,
    };

    const { result } = renderHook(() => useBrokerSocket("caller-1", "tok-ok"));
    const ws = FakeWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage(baseState);
      ws.emitMessage({
        event: "TRANSCRIPT",
        role: "caller",
        text: "Still here.",
      });
    });
    expect(result.current.isEvaluating).toBe(true);

    // Timer tick carries bumped turn_count before the evaluator modifies meters.
    act(() => {
      ws.emitMessage({ ...baseState, turn_count: 2, time_remaining_sec: 54 });
    });
    expect(result.current.isEvaluating).toBe(true);

    // Fallback clears Evaluating Turn if an evaluation genuinely changes no state fields.
    act(() => {
      vi.advanceTimersByTime(6_000);
    });
    expect(result.current.isEvaluating).toBe(false);
  });

  it("keeps isEvaluating true when a timer tick carries a stale evaluation_failed flag from the previous turn", () => {
    const failedTurn1 = {
      event: "STATE_UPDATE",
      chapter_id: "chapter_alpha",
      call_sid: "CA123",
      turn_count: 1,
      time_limit_sec: 240,
      time_remaining_sec: 55,
      compliance: 0.2,
      suspicion: 0.3,
      patience: 0.8,
      leverage_exposed: 0,
      active_tactic: "MIRRORING",
      caller_lies_detected: 0,
      memory_flags: [],
      intel_released: false,
      call_status: "ACTIVE",
      last_intent: null,
      last_tone: null,
      last_delta: null,
      contradiction_detail: null,
      evaluation_failed: true,
    };

    const { result } = renderHook(() => useBrokerSocket("caller-1", "tok-ok"));
    const ws = FakeWebSocket.instances[0];

    act(() => {
      ws.emitOpen();
      ws.emitMessage(failedTurn1);
      ws.emitMessage({
        event: "TRANSCRIPT",
        role: "caller",
        text: "Next offer.",
      });
    });
    expect(result.current.isEvaluating).toBe(true);

    // Timer tick carries bumped turn_count=2 with stale evaluation_failed=true.
    act(() => {
      ws.emitMessage({ ...failedTurn1, turn_count: 2, time_remaining_sec: 54 });
    });
    expect(result.current.isEvaluating).toBe(true);

    // Turn 2 succeeds with updated state -> clears immediately.
    act(() => {
      ws.emitMessage({
        ...failedTurn1,
        turn_count: 2,
        compliance: 0.35,
        last_intent: "leverage",
        evaluation_failed: false,
      });
    });
    expect(result.current.isEvaluating).toBe(false);
  });
});
