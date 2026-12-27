import { useCallback, useEffect, useRef, useState } from "react";
import { Call, Device } from "@twilio/voice-sdk";

import { fetchVoiceToken } from "../services/api";
import type { Difficulty, VoiceStatus } from "../types/broker";

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;
  if (error && typeof error === "object" && "message" in error) {
    return String((error as { message: unknown }).message);
  }
  return "Unknown voice error";
}

export interface TwilioVoice {
  status: VoiceStatus;
  error: string | null;
  isMuted: boolean;
  callSid: string | null;
  uiToken: string | null;
  start: (
    difficulty: Difficulty,
    chapterId: string,
    storyId?: string,
  ) => Promise<void>;
  hangup: () => void;
  toggleMute: () => void;
  sendDigits: (digits: string) => void;
}

/**
 * Twilio Voice JS SDK lifecycle for the Browser SDK path.
 */
export function useTwilioVoice(callerId: string): TwilioVoice {
  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [isMuted, setIsMuted] = useState(false);
  const [callSid, setCallSid] = useState<string | null>(null);
  const [uiTokenState, setUiTokenState] = useState<{
    callerId: string;
    token: string;
  } | null>(null);

  const deviceRef = useRef<Device | null>(null);
  const callRef = useRef<Call | null>(null);
  const sessionEpochRef = useRef(0);

  const teardown = useCallback(() => {
    const call = callRef.current;
    callRef.current = null;
    if (call) {
      call.removeAllListeners();
      call.disconnect();
    }

    const device = deviceRef.current;
    deviceRef.current = null;
    if (device) {
      device.removeAllListeners();
      device.destroy();
    }

    setIsMuted(false);
    setCallSid(null);
  }, []);

  useEffect(() => {
    setUiTokenState(null);
    setError(null);
    setStatus("idle");
    return () => {
      sessionEpochRef.current += 1;
      teardown();
    };
  }, [callerId, teardown]);

  const start = useCallback(
    async (difficulty: Difficulty, chapterId: string, storyId?: string) => {
      const epoch = ++sessionEpochRef.current;
      setError(null);
      setUiTokenState(null);
      teardown();

      try {
        setStatus("requesting-token");
        const issued = await fetchVoiceToken(callerId);
        if (sessionEpochRef.current !== epoch) return;

        setUiTokenState({ callerId, token: issued.ui_token });

        const device = new Device(issued.token, { logLevel: 1 });
        deviceRef.current = device;

        device.on("error", (deviceError) => {
          setError(errorMessage(deviceError));
          setStatus("error");
        });

        setStatus("registering");
        await device.register();
        if (deviceRef.current !== device || sessionEpochRef.current !== epoch) {
          return;
        }

        setStatus("dialing");
        const params: Record<string, string> = {
          chapter_id: chapterId,
          difficulty,
          caller_id: callerId,
          client_type: "browser_sdk",
        };
        if (storyId) params.story_id = storyId;
        const call = await device.connect({ params });
        if (deviceRef.current !== device || sessionEpochRef.current !== epoch) {
          call.disconnect();
          return;
        }
        callRef.current = call;
        setCallSid(call.parameters?.CallSid ?? null);

        call.on("accept", () => {
          setStatus("live");
          setError(null);
        });
        call.on("mute", (muted: boolean) => {
          setIsMuted(muted);
        });
        call.on("disconnect", () => {
          if (callRef.current === call) callRef.current = null;
          setStatus("ended");
          setIsMuted(false);
          setCallSid(null);
        });
        call.on("cancel", () => {
          if (callRef.current === call) callRef.current = null;
          setStatus("ended");
          setIsMuted(false);
          setCallSid(null);
        });
        call.on("error", (callError) => {
          setError(errorMessage(callError));
          setStatus("error");
        });

        if (call.status() === "open") {
          setStatus("live");
        }
      } catch (caught) {
        if (sessionEpochRef.current !== epoch) return;
        setUiTokenState(null);
        setError(errorMessage(caught));
        setStatus("error");
        teardown();
      }
    },
    [callerId, teardown],
  );

  const hangup = useCallback(() => {
    sessionEpochRef.current += 1;
    if (!callRef.current) setUiTokenState(null);
    teardown();
    setStatus("ended");
  }, [teardown]);

  const toggleMute = useCallback(() => {
    const call = callRef.current;
    if (!call) return;
    const next = !call.isMuted();
    call.mute(next);
    setIsMuted(next);
  }, []);

  const sendDigits = useCallback((digits: string) => {
    const call = callRef.current;
    if (!call || !digits) return;
    call.sendDigits(digits);
  }, []);

  return {
    status,
    error,
    isMuted,
    callSid,
    uiToken: uiTokenState?.callerId === callerId ? uiTokenState.token : null,
    start,
    hangup,
    toggleMute,
    sendDigits,
  };
}
