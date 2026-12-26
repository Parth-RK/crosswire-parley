import { useCallback, useEffect, useRef, useState } from "react";

import type {
  BrokerState,
  SocketStatus,
  TranscriptEntry,
  TranscriptRole,
} from "../types/broker";

const MAX_RECONNECT_DELAY_MS = 8_000;
const MAX_TRANSCRIPT_ITEMS = 50;
const WS_POLICY_VIOLATION = 1008;

export interface BrokerSocket {
  state: BrokerState | null;
  transcript: TranscriptEntry[];
  connected: boolean;
  status: SocketStatus;
  authError: string | null;
  reconnectCount: number;
}

interface RawTranscriptFrame {
  event: "TRANSCRIPT";
  role?: TranscriptRole;
  text?: string;
  tactic?: string;
}

/**
 * Authenticated, reconnectable read-only subscription to `/ws/ui/{caller_id}`.
 * Stays in clean standby when `uiToken` is null (no socket opened, no 1008 error).
 */
export function useBrokerSocket(
  callerId: string,
  uiToken: string | null,
  enabled = true,
): BrokerSocket {
  const [state, setState] = useState<BrokerState | null>(null);
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [connected, setConnected] = useState(false);
  const [status, setStatus] = useState<SocketStatus>("standby");
  const [authError, setAuthError] = useState<string | null>(null);
  const [reconnectCount, setReconnectCount] = useState(0);

  const socketRef = useRef<WebSocket | null>(null);
  const retryRef = useRef<number | null>(null);
  const attemptRef = useRef(0);
  const closedByUsRef = useRef(false);
  const lastCallSidRef = useRef<string | null>(null);
  const entryCounterRef = useRef(0);

  useEffect(() => {
    lastCallSidRef.current = null;
    setState(null);
    setTranscript([]);
  }, [callerId]);

  const connect = useCallback(() => {
    if (!enabled || !callerId || !uiToken) return;

    setStatus(attemptRef.current > 0 ? "retrying" : "connecting");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/ws/ui/${encodeURIComponent(callerId)}?token=${encodeURIComponent(uiToken)}`;
    const socket = new WebSocket(url);
    socketRef.current = socket;

    socket.onopen = () => {
      if (socketRef.current !== socket) return;
      attemptRef.current = 0;
      setConnected(true);
      setStatus("live");
      setAuthError(null);
    };

    socket.onmessage = (event: MessageEvent<string>) => {
      if (socketRef.current !== socket) return;
      try {
        const payload = JSON.parse(event.data) as
          | BrokerState
          | RawTranscriptFrame;
        if (!payload || typeof payload !== "object") return;

        if (
          payload.event === "STATE_UPDATE" ||
          payload.event === "SESSION_ENDED"
        ) {
          if (
            lastCallSidRef.current &&
            lastCallSidRef.current !== payload.call_sid
          ) {
            setTranscript([]);
          }
          lastCallSidRef.current = payload.call_sid;
          setState(payload);
        } else if (payload.event === "TRANSCRIPT" && payload.text) {
          entryCounterRef.current += 1;
          const entry: TranscriptEntry = {
            id: `${Date.now()}-${entryCounterRef.current}`,
            role: payload.role ?? "system",
            text: payload.text,
            tactic: payload.tactic ?? "",
          };
          setTranscript((prev) => [...prev, entry].slice(-MAX_TRANSCRIPT_ITEMS));
        }
      } catch {
        // Ignore malformed frames.
      }
    };

    socket.onerror = () => {
      if (socketRef.current === socket) socket.close();
    };

    socket.onclose = (event: CloseEvent) => {
      if (socketRef.current !== socket) return;
      setConnected(false);
      socketRef.current = null;
      if (closedByUsRef.current) return;

      if (event.code === WS_POLICY_VIOLATION) {
        setStatus("auth-error");
        setAuthError("State stream token rejected or expired.");
        return;
      }

      const delay = Math.min(
        MAX_RECONNECT_DELAY_MS,
        400 * 2 ** attemptRef.current,
      );
      attemptRef.current += 1;
      setReconnectCount((count) => count + 1);
      setStatus("retrying");
      retryRef.current = window.setTimeout(connect, delay);
    };
  }, [callerId, uiToken, enabled]);

  useEffect(() => {
    closedByUsRef.current = false;
    attemptRef.current = 0;
    setReconnectCount(0);
    setAuthError(null);

    if (!enabled || !callerId || !uiToken) {
      setConnected(false);
      setStatus("standby");
      return;
    }

    connect();

    return () => {
      closedByUsRef.current = true;
      if (retryRef.current !== null) {
        window.clearTimeout(retryRef.current);
        retryRef.current = null;
      }
      const current = socketRef.current;
      socketRef.current = null;
      current?.close();
      setConnected(false);
    };
  }, [callerId, uiToken, enabled, connect]);

  return { state, transcript, connected, status, authError, reconnectCount };
}
