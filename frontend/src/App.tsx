import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BadgeDollarSign,
  Headphones,
  Loader2,
  Lock,
  PhoneCall,
  Plus,
  Radio,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { AuctionTimer } from "./components/dialer/AuctionTimer";
import { CallControls } from "./components/dialer/CallControls";
import { DifficultySelector } from "./components/dialer/DifficultySelector";
import { IdentityMemoryPanel } from "./components/dialer/IdentityMemoryPanel";
import { HeaderBar } from "./components/layout/HeaderBar";
import { DecryptTerminal } from "./components/payoff/DecryptTerminal";
import { DossierModal } from "./components/payoff/DossierModal";
import { PostLossDebrief } from "./components/payoff/PostLossDebrief";
import { DealDeskStrip } from "./components/telemetry/DealDeskStrip";
import { PsychMeters } from "./components/telemetry/PsychMeters";
import { useBrokerSocket } from "./hooks/useBrokerSocket";
import { useCallerId } from "./hooks/useCallerId";
import { useChapters } from "./hooks/useChapters";
import { useHealth } from "./hooks/useHealth";
import { useTwilioVoice } from "./hooks/useTwilioVoice";
import {
  fetchCallerMemory,
  fetchSessionStatus,
  generateCustomStory,
  rotateCallerIdentity,
  stageEscrow,
} from "./services/api";
import {
  formatDuration,
  formatTimestamp,
  titleCase,
} from "./services/format";
import type {
  CallerMemoryResponse,
  CallPhase,
  CallStatus,
  Difficulty,
  SessionStatusResponse,
  StoryPackSummary,
  VerifyIntelResult,
} from "./types/broker";

const IDLE_WARNING_MS = 15_000;

const PHASE_META: Record<
  CallPhase,
  { label: string; tone: string; dot: string }
> = {
  standby: {
    label: "Standby",
    tone: "border-noir-600 bg-noir-850 text-noir-400",
    dot: "bg-noir-500",
  },
  connecting: {
    label: "Connecting",
    tone: "border-gold/50 bg-gold/10 text-gold",
    dot: "bg-gold animate-pulse",
  },
  live: {
    label: "Live",
    tone: "border-crt/50 bg-crt/10 text-crt",
    dot: "bg-crt animate-pulse",
  },
  evaluating: {
    label: "Evaluating Turn",
    tone: "border-sky-400/50 bg-sky-400/10 text-sky-300",
    dot: "bg-sky-300 animate-pulse",
  },
  "idle-warning": {
    label: "Idle Warning",
    tone: "border-gold/60 bg-gold/15 text-gold",
    dot: "bg-gold animate-pulse",
  },
  ended: {
    label: "Ended",
    tone: "border-noir-600 bg-noir-850 text-noir-300",
    dot: "bg-noir-400",
  },
};

function isLossStatus(status: CallStatus | undefined): boolean {
  return (
    status === "LOST_SUSPICION" ||
    status === "LOST_PATIENCE" ||
    status === "LOST_SOLD_TO_RIVAL"
  );
}

function shortIdentity(value: string): string {
  if (value.length <= 30) return value;
  return `${value.slice(0, 14)}…${value.slice(-10)}`;
}

function callStatusLabel(
  status: CallStatus | undefined,
  rivalLabel: string,
): string {
  if (!status) return "STANDBY";
  switch (status) {
    case "ACTIVE":
      return "NEGOTIATION ACTIVE";
    case "WON":
      return "DEAL CLOSED";
    case "LOST_SUSPICION":
      return "SUSPICION TERMINATED";
    case "LOST_PATIENCE":
      return "PATIENCE TERMINATED";
    case "LOST_SOLD_TO_RIVAL":
      return `OUTBID BY ${rivalLabel.toUpperCase()}`;
    default:
      return titleCase(status);
  }
}

export default function App() {
  const { callerId, applyCallerId, rotateCallerId } = useCallerId();
  const {
    chapters,
    activeChapter,
    activeChapterId,
    setActiveChapterId,
    loading: chaptersLoading,
    error: chaptersError,
    retry: retryChapters,
  } = useChapters();
  const { health, error: healthError } = useHealth();
  const [difficulty, setDifficulty] = useState<Difficulty | null>(null);
  const [callDifficulty, setCallDifficulty] = useState<Difficulty | null>(null);
  const [selectedStoryId, setSelectedStoryId] = useState<string | null>(null);
  const [customStory, setCustomStory] = useState<StoryPackSummary | null>(null);
  const [customDrawerOpen, setCustomDrawerOpen] = useState(false);
  const [customSeed, setCustomSeed] = useState("");
  const [generatingStory, setGeneratingStory] = useState(false);
  const [storyGenError, setStoryGenError] = useState<string | null>(null);
  const [dossier, setDossier] = useState<VerifyIntelResult | null>(null);
  const [lastVerifiedDossier, setLastVerifiedDossier] =
    useState<VerifyIntelResult | null>(null);
  const [sessionStatus, setSessionStatus] =
    useState<SessionStatusResponse | null>(null);
  const [callerMemory, setCallerMemory] =
    useState<CallerMemoryResponse | null>(null);
  const [memoryRefreshTick, setMemoryRefreshTick] = useState(0);
  const [stagedPin, setStagedPin] = useState<string | null>(null);
  const [escrowStaging, setEscrowStaging] = useState(false);
  const [escrowError, setEscrowError] = useState<string | null>(null);

  const voice = useTwilioVoice(callerId);
  const socket = useBrokerSocket(callerId, voice.uiToken);
  const wiretapRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const pendingDifficultyRef = useRef<Difficulty | null>(null);
  const [liveStartedAt, setLiveStartedAt] = useState<number | null>(null);
  const [isIdleWarning, setIsIdleWarning] = useState(false);

  const handleWiretapScroll = useCallback(() => {
    const el = wiretapRef.current;
    if (!el) return;
    stickToBottomRef.current =
      el.scrollHeight - el.scrollTop - el.clientHeight < 48;
  }, []);

  useEffect(() => {
    document.title = activeChapter
      ? `${activeChapter.title.toUpperCase()} // CROSSWIRE PARLEY`
      : "CROSSWIRE PARLEY";
  }, [activeChapter]);

  useEffect(() => {
    if (voice.status === "live") {
      setLiveStartedAt((prev) => prev ?? Date.now());
    } else {
      setLiveStartedAt(null);
    }
    if (voice.status === "error") {
      pendingDifficultyRef.current = null;
    }
  }, [voice.status]);

  useEffect(() => {
    if (!activeChapter) return;
    setDifficulty((current) =>
      current && activeChapter.difficulties[current]
        ? current
        : activeChapter.default_difficulty,
    );
    setCallDifficulty(null);
    pendingDifficultyRef.current = null;
    setSelectedStoryId(activeChapter.default_story_id ?? activeChapter.stories?.[0]?.story_id ?? null);
    setCustomStory(null);
    setCustomDrawerOpen(false);
    setStoryGenError(null);
    setDossier(null);
    setLastVerifiedDossier(null);
    setStagedPin(null);
    setEscrowError(null);
  }, [activeChapterId, activeChapter]);

  const activeState =
    socket.state &&
    activeChapterId &&
    socket.state.chapter_id === activeChapterId
      ? socket.state
      : null;

  useEffect(() => {
    if (!activeState?.call_sid || !pendingDifficultyRef.current) return;
    setCallDifficulty(pendingDifficultyRef.current);
    pendingDifficultyRef.current = null;
  }, [activeState?.call_sid]);

  const visibleTranscript = activeState ? socket.transcript : [];
  const lastTranscriptId =
    visibleTranscript[visibleTranscript.length - 1]?.id ?? null;

  useEffect(() => {
    if (visibleTranscript.length === 0) {
      stickToBottomRef.current = true;
      return;
    }
    const el = wiretapRef.current;
    if (el && stickToBottomRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [lastTranscriptId, visibleTranscript.length]);

  const lastActivity = socket.lastActivityAt ?? liveStartedAt;

  useEffect(() => {
    if (voice.status !== "live" || socket.isEvaluating || lastActivity === null) {
      setIsIdleWarning(false);
      return;
    }
    const remainingMs = IDLE_WARNING_MS - (Date.now() - lastActivity);
    if (remainingMs <= 0) {
      setIsIdleWarning(true);
      return;
    }
    setIsIdleWarning(false);
    const id = window.setTimeout(() => setIsIdleWarning(true), remainingMs);
    return () => window.clearTimeout(id);
  }, [voice.status, socket.isEvaluating, lastActivity]);

  useEffect(() => {
    if (!callerId || !activeChapterId) {
      setSessionStatus(null);
      return;
    }
    const controller = new AbortController();
    fetchSessionStatus(callerId, activeChapterId, controller.signal)
      .then((status) => {
        if (!controller.signal.aborted) {
          setSessionStatus(status);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSessionStatus((prev) =>
            prev &&
            prev.caller_id === callerId &&
            prev.chapter_id === activeChapterId
              ? prev
              : null,
          );
        }
      });
    return () => {
      controller.abort();
    };
  }, [
    callerId,
    activeChapterId,
    activeState?.call_sid,
    activeState?.intel_released,
    activeState?.event,
  ]);

  const busy =
    voice.status === "requesting-token" ||
    voice.status === "registering" ||
    voice.status === "dialing" ||
    voice.status === "live";
  const isLive = voice.status === "live";
  const modeLabel = busy
    ? "browser"
    : voice.status === "ended"
      ? "ended"
      : "standby";

  const selectedDifficulty: Difficulty | null = activeChapter
    ? difficulty && activeChapter.difficulties[difficulty]
      ? difficulty
      : activeChapter.default_difficulty
    : null;
  const tierMeta =
    activeChapter && selectedDifficulty
      ? activeChapter.difficulties[selectedDifficulty]
      : null;
  const sessionDifficulty: Difficulty | null =
    activeState &&
    callDifficulty &&
    activeChapter?.difficulties[callDifficulty]
      ? callDifficulty
      : selectedDifficulty;
  const sessionTierMeta =
    activeChapter && sessionDifficulty
      ? activeChapter.difficulties[sessionDifficulty]
      : tierMeta;
  const effectiveTotalSeconds =
    activeState && activeState.time_limit_sec > 0
      ? activeState.time_limit_sec
      : (sessionTierMeta?.time_limit_sec ?? 0);
  const winThreshold = sessionTierMeta?.win_threshold ?? 0;

  const unlockedFromLive =
    Boolean(activeState?.intel_released) || activeState?.call_status === "WON";
  const unlockedFromHistory =
    Boolean(sessionStatus?.has_released_session) &&
    sessionStatus?.chapter_id === activeChapterId &&
    Boolean(sessionStatus?.intel_released);
  // Once a live or terminal call state is present, only that call controls unlock; history is reload fallback.
  const unlocked = activeState ? unlockedFromLive : unlockedFromHistory;

  const presetStories = activeChapter?.stories ?? [];
  const activeStory: StoryPackSummary | null = (() => {
    if (customStory && selectedStoryId === customStory.story_id) {
      return customStory;
    }
    if (presetStories.length === 0) return null;
    return (
      presetStories.find((item) => item.story_id === selectedStoryId) ??
      presetStories.find((item) => item.story_id === activeChapter?.default_story_id) ??
      presetStories[0]
    );
  })();
  const activeBrief = activeStory?.brief ?? activeChapter?.story ?? null;
  const activeTierOverlay =
    selectedDifficulty && activeStory?.tier_overlays?.[selectedDifficulty]
      ? activeStory.tier_overlays[selectedDifficulty]
      : undefined;
  const activeTierLabel =
    activeTierOverlay?.tier_label || tierMeta?.tier_label || "";
  const activeTierStakes =
    activeTierOverlay?.tier_stakes || tierMeta?.tier_stakes || "";
  const sessionTierOverlay =
    sessionDifficulty && activeStory?.tier_overlays?.[sessionDifficulty]
      ? activeStory.tier_overlays[sessionDifficulty]
      : undefined;
  const sessionTierLabel =
    sessionTierOverlay?.tier_label || sessionTierMeta?.tier_label || "";

  const handleStart = useCallback(async () => {
    if (!activeChapterId || !selectedDifficulty) return;
    pendingDifficultyRef.current = selectedDifficulty;
    setDossier(null);
    setLastVerifiedDossier(null);
    setStagedPin(null);
    setEscrowError(null);
    await voice.start(selectedDifficulty, activeChapterId, activeStory?.story_id);
  }, [selectedDifficulty, activeChapterId, activeStory?.story_id, voice]);

  const handleStageEscrow = useCallback(
    async (amountUsd: number) => {
      if (!activeState?.call_sid || !voice.uiToken || escrowStaging) return;
      setEscrowStaging(true);
      setEscrowError(null);
      try {
        const key =
          typeof crypto !== "undefined" && "randomUUID" in crypto
            ? crypto.randomUUID()
            : `escrow-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
        const res = await stageEscrow({
          callSid: activeState.call_sid,
          callerId,
          uiToken: voice.uiToken,
          amountUsd,
          idempotencyKey: key,
        });
        if (res.escrow_pin) {
          setStagedPin(res.escrow_pin);
        }
      } catch (caught) {
        setEscrowError(
          caught instanceof Error ? caught.message : String(caught),
        );
      } finally {
        setEscrowStaging(false);
      }
    },
    [activeState?.call_sid, callerId, escrowStaging, voice.uiToken],
  );

  const handleGenerateCustom = useCallback(
    async (seedOverride?: string) => {
      if (!activeChapterId || busy || generatingStory) return;
      const seed = (seedOverride ?? customSeed).trim();
      if (!seed) {
        setStoryGenError("Enter a short premise or click a vibe chip.");
        return;
      }
      setGeneratingStory(true);
      setStoryGenError(null);
      try {
        const created = await generateCustomStory({
          chapterId: activeChapterId,
          callerId,
          promptSeed: seed,
        });
        setCustomStory(created);
        setSelectedStoryId(created.story_id);
        setCustomDrawerOpen(false);
        setCustomSeed("");
      } catch (caught) {
        setStoryGenError(
          caught instanceof Error ? caught.message : String(caught),
        );
      } finally {
        setGeneratingStory(false);
      }
    },
    [activeChapterId, busy, callerId, customSeed, generatingStory],
  );

  const handleNewIdentity = useCallback(async (): Promise<string | null> => {
    if (busy) return null;
    let nextId: string;
    if (activeChapterId) {
      try {
        const res = await rotateCallerIdentity({
          previousCallerId: callerId,
          chapterId: activeChapterId,
        });
        nextId = applyCallerId(res.new_caller_id);
      } catch (caught) {
        if (caught instanceof Error && caught.message.includes("rate limit")) {
          throw caught;
        }
        nextId = rotateCallerId();
      }
    } else {
      nextId = rotateCallerId();
    }
    setCallDifficulty(null);
    pendingDifficultyRef.current = null;
    setCustomStory(null);
    setSelectedStoryId(activeChapter?.default_story_id ?? presetStories[0]?.story_id ?? null);
    setDossier(null);
    setLastVerifiedDossier(null);
    setSessionStatus(null);
    setCallerMemory(null);
    setStagedPin(null);
    setEscrowError(null);
    setMemoryRefreshTick((n) => n + 1);
    return nextId;
  }, [
    busy,
    callerId,
    activeChapterId,
    activeChapter?.default_story_id,
    presetStories,
    applyCallerId,
    rotateCallerId,
  ]);

  const activeStoryIdForMemory = activeStory?.story_id ?? null;

  useEffect(() => {
    if (!callerId || !activeChapterId) {
      setCallerMemory(null);
      return;
    }
    const controller = new AbortController();
    fetchCallerMemory(
      callerId,
      activeChapterId,
      activeStoryIdForMemory,
      controller.signal,
    )
      .then((data) => {
        if (!controller.signal.aborted) {
          setCallerMemory(data);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setCallerMemory(null);
        }
      });
    return () => {
      controller.abort();
    };
  }, [
    callerId,
    activeChapterId,
    activeStoryIdForMemory,
    activeState?.event,
    memoryRefreshTick,
  ]);

  const handleVerified = useCallback((result: VerifyIntelResult) => {
    setDossier(result);
    setLastVerifiedDossier(result);
    setSessionStatus((prev) =>
      prev ? { ...prev, intel_verified: true } : prev,
    );
    setMemoryRefreshTick((n) => n + 1);
  }, []);

  const handleEscalate = useCallback(
    async (nextTier: Difficulty) => {
      if (!activeChapterId || busy) return;
      setDifficulty(nextTier);
      pendingDifficultyRef.current = nextTier;
      setDossier(null);
      setLastVerifiedDossier(null);
      setStagedPin(null);
      setEscrowError(null);
      await voice.start(nextTier, activeChapterId, activeStory?.story_id);
    },
    [activeChapterId, activeStory?.story_id, busy, voice],
  );

  const elapsedSec = activeState
    ? Math.max(0, effectiveTotalSeconds - activeState.time_remaining_sec)
    : null;
  const callPhase: CallPhase = (() => {
    if (activeState?.call_status && activeState.call_status !== "ACTIVE") {
      return "ended";
    }
    if (
      voice.status === "requesting-token" ||
      voice.status === "registering" ||
      voice.status === "dialing"
    ) {
      return "connecting";
    }
    if (voice.status === "live") {
      if (socket.isEvaluating) return "evaluating";
      if (isIdleWarning) return "idle-warning";
      return "live";
    }
    if (voice.status === "ended") return "ended";
    return "standby";
  })();
  const phaseMeta = PHASE_META[callPhase];
  const outcomeAnnouncement =
    activeChapter &&
    activeState?.call_status &&
    activeState.call_status !== "ACTIVE"
      ? `Call ended: ${callStatusLabel(activeState.call_status, activeChapter.rival_label)}.`
      : "";

  return (
    <div className="relative min-h-screen overflow-hidden bg-noir-950 text-noir-200">
      <div className="pointer-events-none fixed inset-0 z-0 [background:radial-gradient(circle_at_18%_12%,rgba(88,255,161,0.08),transparent_38%),radial-gradient(circle_at_86%_6%,rgba(255,93,93,0.07),transparent_34%),linear-gradient(180deg,#040607_0%,#070b0d_52%,#040607_100%)]" />
      <div className="pointer-events-none fixed inset-0 z-0 opacity-[0.035] [background-image:repeating-linear-gradient(0deg,transparent,transparent_2px,#58ffa1_3px)]" />
      <div className="pointer-events-none fixed inset-x-0 top-0 z-0 h-40 bg-gradient-to-b from-crt/[0.04] to-transparent" />

      <HeaderBar
        chapters={chapters}
        activeChapter={activeChapter}
        onSelectChapter={setActiveChapterId}
        busy={busy}
        voiceStatus={voice.status}
        socketStatus={socket.status}
        reconnectCount={socket.reconnectCount}
        health={health}
        healthError={healthError}
      />

      <main className="relative z-10 mx-auto max-w-6xl px-4 pb-14 pt-6">
        <div className="sr-only" role="status">
          {outcomeAnnouncement}
        </div>
        {chaptersError && (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border border-alert/60 bg-alert/10 px-4 py-3 font-mono text-xs text-alert">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>
                Backend unreachable — failed to load /api/chapters:{" "}
                {chaptersError}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void retryChapters()}
              className="inline-flex items-center gap-1.5 border border-alert/60 bg-alert/10 px-3 py-1 text-[10px] uppercase tracking-[0.18em] text-alert transition hover:bg-alert/20"
            >
              <RefreshCcw className="h-3 w-3" />
              Retry
            </button>
          </div>
        )}

        {socket.authError && (
          <div className="mb-4 flex items-center gap-2 border border-alert/60 bg-alert/10 px-4 py-3 font-mono text-xs text-alert">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            <span>{socket.authError} Start a new call to refresh access.</span>
          </div>
        )}

        {!activeChapter || !tierMeta ? (
          <section className="border border-noir-600 bg-noir-900/80 px-6 py-12 text-center font-mono text-xs uppercase tracking-[0.2em] text-noir-400">
            {chaptersLoading ? (
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin text-crt" />
                Loading chapter catalog...
              </span>
            ) : (
              <span>No chapter data available. Verify the backend is running.</span>
            )}
          </section>
        ) : (
          <>
            <div className="grid gap-4 lg:grid-cols-[0.95fr_1.05fr]">
              <div className="space-y-4">
                <section className="animate-rise-in border border-noir-600 bg-noir-900/80">
                  <header className="flex items-center justify-between border-b border-noir-700 px-4 py-3">
                    <div className="flex items-center gap-2">
                      <PhoneCall className="h-4 w-4 text-crt" />
                      <h2 className="font-mono text-[11px] uppercase tracking-[0.22em] text-noir-300">
                        Dialer
                      </h2>
                    </div>
                    <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
                      {tierMeta.accent}
                    </span>
                  </header>

                  <div className="space-y-4 px-4 py-4">
                    <DifficultySelector
                      value={selectedDifficulty ?? activeChapter.default_difficulty}
                      difficulties={activeChapter.difficulties}
                      onChange={setDifficulty}
                      disabled={busy}
                    />

                    <CallControls
                      busy={busy}
                      isLive={isLive}
                      isMuted={voice.isMuted}
                      turnCount={activeState?.turn_count ?? 0}
                      liesDetected={activeState?.caller_lies_detected ?? 0}
                      onStart={handleStart}
                      onHangup={voice.hangup}
                      onToggleMute={voice.toggleMute}
                      onSendDtmf={voice.sendDigits}
                    />

                    <div className="border border-noir-700 bg-noir-950/60 px-3 py-2">
                      <div className="flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
                        <span className="flex items-center gap-1.5">
                          <Headphones className="h-3 w-3" /> identity
                        </span>
                        <span className="text-noir-300" title={callerId}>
                          {shortIdentity(callerId)}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
                        <span className="flex items-center gap-1.5">
                          <Activity className="h-3 w-3" /> outcome
                        </span>
                        <span
                          className={
                            activeState?.call_status &&
                            activeState.call_status !== "ACTIVE"
                              ? "text-alert"
                              : "text-noir-300"
                          }
                        >
                          {callStatusLabel(
                            activeState?.call_status ??
                              (unlockedFromHistory
                                ? sessionStatus?.call_status
                                : undefined),
                            activeChapter.rival_label,
                          )}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
                        <span className="flex items-center gap-1.5">
                          <Lock className="h-3 w-3" /> call sid
                        </span>
                        <span className="truncate text-noir-400">
                          {voice.callSid ??
                            activeState?.call_sid ??
                            (unlockedFromHistory
                              ? sessionStatus?.call_sid
                              : undefined) ??
                            "—"}
                        </span>
                      </div>
                    </div>

                    {voice.error && (
                      <div className="border border-alert/50 bg-alert/10 px-3 py-2">
                        <div className="flex items-start gap-2 font-mono text-xs text-alert">
                          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                          <span>{voice.error}</span>
                        </div>
                        <p className="mt-1 pl-6 font-mono text-[10px] leading-relaxed text-alert">
                          Browser calls need TWILIO_ACCOUNT_SID,
                          TWILIO_API_KEY_* and TWILIO_TWIML_APP_SID. For a $0
                          dry run, use the CLI harness.
                        </p>
                      </div>
                    )}

                    {activeState?.call_status &&
                      activeState.call_status !== "ACTIVE" && (
                        <div className="flex items-center gap-2 border border-alert/40 bg-alert/10 px-3 py-2 font-mono text-[11px] uppercase tracking-[0.16em] text-alert">
                          <ShieldAlert className="h-4 w-4" />
                          {callStatusLabel(
                            activeState.call_status,
                            activeChapter.rival_label,
                          )}
                        </div>
                      )}
                  </div>
                </section>

                <section className="animate-rise-in border border-noir-600 bg-noir-900/70 px-4 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.2em]">
                    <span className="flex items-center gap-2 text-crt">
                      <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
                      {activeBrief?.case_code || "counter-intel brief"}
                      {activeStory?.source === "custom" && (
                        <span className="border border-gold/50 bg-gold/10 px-1.5 py-0.5 text-[10px] tracking-[0.12em] text-gold">
                          Generated
                        </span>
                      )}
                    </span>
                    {activeTierLabel && (
                      <span className="border border-noir-600 bg-noir-950/70 px-2 py-0.5 text-noir-300">
                        {activeTierLabel}
                      </span>
                    )}
                  </div>

                  {(presetStories.length > 1 || activeChapter.allows_custom_story) && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 border-b border-noir-800 pb-3 font-mono text-[10px] uppercase tracking-[0.12em]">
                      {presetStories.map((story) => {
                        const selected =
                          !customDrawerOpen &&
                          activeStory?.story_id === story.story_id;
                        return (
                          <button
                            key={story.story_id}
                            type="button"
                            disabled={busy}
                            onClick={() => {
                              setSelectedStoryId(story.story_id);
                              setCustomDrawerOpen(false);
                              setStoryGenError(null);
                            }}
                            className={[
                              "border px-2.5 py-1 transition disabled:cursor-not-allowed disabled:opacity-40",
                              selected
                                ? "border-crt/60 bg-crt/10 text-crt"
                                : "border-noir-700 bg-noir-950/60 text-noir-400 hover:border-noir-500 hover:text-noir-200",
                            ].join(" ")}
                          >
                            {story.title}
                          </button>
                        );
                      })}
                      {customStory && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => {
                            setSelectedStoryId(customStory.story_id);
                            setCustomDrawerOpen(false);
                          }}
                          className={[
                            "border px-2.5 py-1 transition disabled:cursor-not-allowed disabled:opacity-40",
                            !customDrawerOpen &&
                            activeStory?.story_id === customStory.story_id
                              ? "border-gold/60 bg-gold/15 text-gold"
                              : "border-noir-700 bg-noir-950/60 text-noir-400 hover:border-gold/40 hover:text-gold",
                          ].join(" ")}
                        >
                          {customStory.title}
                        </button>
                      )}
                      {activeChapter.allows_custom_story && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => {
                            setCustomDrawerOpen((open) => !open);
                            setStoryGenError(null);
                          }}
                          className={[
                            "inline-flex items-center gap-1 border px-2.5 py-1 transition disabled:cursor-not-allowed disabled:opacity-40",
                            customDrawerOpen
                              ? "border-gold/70 bg-gold/15 text-gold"
                              : "border-noir-600 bg-noir-850/70 text-noir-300 hover:border-gold/50 hover:text-gold",
                          ].join(" ")}
                        >
                          <Plus className="h-3 w-3" />
                          Custom
                        </button>
                      )}
                    </div>
                  )}

                  {customDrawerOpen && (
                    <div className="mt-3 space-y-2.5 border border-gold/35 bg-noir-950/80 px-3 py-3">
                      <label
                        htmlFor="custom-story-seed"
                        className="block font-mono text-[10px] uppercase tracking-[0.16em] text-gold"
                      >
                        Draft a custom premise for {activeChapter.npc_codename}
                      </label>
                      <div className="flex flex-wrap gap-2">
                        <input
                          id="custom-story-seed"
                          type="text"
                          value={customSeed}
                          onChange={(event) => setCustomSeed(event.target.value)}
                          maxLength={200}
                          disabled={generatingStory}
                          placeholder="Describe the deal, secret, or crisis..."
                          className="min-w-0 flex-1 border border-noir-600 bg-black/50 px-3 py-1.5 font-mono text-xs text-noir-100 placeholder:text-noir-500 focus:border-gold/60 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={generatingStory || !customSeed.trim()}
                          onClick={() => void handleGenerateCustom()}
                          className="inline-flex items-center gap-1.5 border border-gold/70 bg-gold/15 px-3 py-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-gold transition hover:bg-gold/25 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          {generatingStory ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <Sparkles className="h-3 w-3" />
                          )}
                          {generatingStory ? "Generating" : "Generate Case"}
                        </button>
                      </div>
                      {(activeChapter.custom_story_examples?.length ?? 0) > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          {activeChapter.custom_story_examples?.map((example) => (
                            <button
                              key={example}
                              type="button"
                              disabled={generatingStory}
                              onClick={() => setCustomSeed(example)}
                              className="border border-noir-700 bg-noir-900 px-2 py-0.5 font-mono text-[10px] text-noir-300 transition hover:border-crt/50 hover:text-crt disabled:opacity-40"
                            >
                              {example}
                            </button>
                          ))}
                          <button
                            type="button"
                            disabled={generatingStory}
                            onClick={() => {
                              const examples =
                                activeChapter.custom_story_examples ?? [];
                              if (examples.length === 0) return;
                              const pick =
                                examples[
                                  Math.floor(Math.random() * examples.length)
                                ];
                              setCustomSeed(pick);
                              void handleGenerateCustom(pick);
                            }}
                            className="border border-gold/40 bg-gold/5 px-2 py-0.5 font-mono text-[10px] text-gold transition hover:bg-gold/15 disabled:opacity-40"
                          >
                            Surprise me
                          </button>
                        </div>
                      )}
                      {storyGenError && (
                        <p className="font-mono text-[11px] text-alert">
                          {storyGenError}
                        </p>
                      )}
                    </div>
                  )}

                  {activeBrief ? (
                    <div className="mt-3 space-y-3">
                      <p className="text-sm leading-relaxed text-noir-100">
                        {activeBrief.hook}
                      </p>

                      <dl className="space-y-1.5 border border-noir-700 bg-noir-950/60 px-3 py-2.5 font-mono text-[11px] leading-snug">
                        <div className="grid grid-cols-[56px_1fr] gap-2">
                          <dt className="text-[10px] uppercase tracking-[0.14em] text-noir-500">
                            Role
                          </dt>
                          <dd className="text-noir-200">
                            {activeBrief.player_role}
                          </dd>
                        </div>
                        <div className="grid grid-cols-[56px_1fr] gap-2">
                          <dt className="text-[10px] uppercase tracking-[0.14em] text-noir-500">
                            Need
                          </dt>
                          <dd className="text-noir-200">
                            {activeBrief.objective}
                          </dd>
                        </div>
                        <div className="grid grid-cols-[56px_1fr] gap-2">
                          <dt className="text-[10px] uppercase tracking-[0.14em] text-noir-500">
                            Rival
                          </dt>
                          <dd className="text-noir-300">
                            {activeBrief.rival_threat}
                          </dd>
                        </div>
                      </dl>

                      {activeTierStakes && (
                        <p className="border-l-2 border-gold/60 bg-gold/5 px-3 py-2 font-mono text-[11px] leading-relaxed text-gold">
                          {activeTierStakes}
                        </p>
                      )}

                      {activeBrief.cover_angles.length > 0 && (
                        <div>
                          <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
                            Playable angles
                          </div>
                          <ul className="mt-1.5 grid gap-1.5 sm:grid-cols-3">
                            {activeBrief.cover_angles.map((angle) => (
                              <li
                                key={angle.label}
                                title={angle.hint}
                                className="border border-noir-700 bg-noir-850/70 px-2.5 py-2"
                              >
                                <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-crt">
                                  {angle.label}
                                </div>
                                <p className="mt-0.5 text-[11px] leading-snug text-noir-400">
                                  {angle.hint}
                                </p>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {activeChapter.briefing_steps.length > 0 && (
                        <details className="border-t border-noir-800 pt-2.5">
                          <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500 transition hover:text-crt">
                            Mechanics
                          </summary>
                          <ol className="mt-2 space-y-1.5 text-xs leading-relaxed text-noir-400">
                            {activeChapter.briefing_steps.map((step, index) => (
                              <li key={step} className="flex gap-2">
                                <span className="font-mono text-[10px] text-crt">
                                  {String(index + 1).padStart(2, "0")}
                                </span>
                                <span>{step}</span>
                              </li>
                            ))}
                          </ol>
                        </details>
                      )}
                    </div>
                  ) : (
                    <ol className="mt-3 space-y-2 text-sm leading-relaxed text-noir-300">
                      {activeChapter.briefing_steps.map((step, index) => (
                        <li key={step} className="flex gap-2">
                          <span className="font-mono text-[10px] text-crt">
                            {String(index + 1).padStart(2, "0")}
                          </span>
                          <span>{step}</span>
                        </li>
                      ))}
                    </ol>
                  )}

                  <IdentityMemoryPanel
                    callerId={callerId}
                    npcCodename={activeChapter.npc_codename}
                    memory={callerMemory}
                    isCustomStory={activeStory?.source === "custom"}
                    busy={busy}
                    onRotate={handleNewIdentity}
                  />
                </section>
              </div>

              <div className="space-y-4">
                <AuctionTimer
                  seconds={activeState?.time_remaining_sec}
                  totalSeconds={effectiveTotalSeconds}
                  running={isLive}
                  socketStatus={socket.status}
                  modeLabel={modeLabel}
                  callStatus={activeState?.call_status}
                  npcCodename={activeChapter.npc_codename}
                  rivalLabel={activeChapter.rival_label}
                />
                <PsychMeters
                  state={activeState}
                  winThreshold={winThreshold}
                  initialStats={sessionTierMeta ?? undefined}
                  npcCodename={activeChapter.npc_codename}
                  tactics={activeChapter.tactics}
                />

                <DealDeskStrip
                  state={activeState}
                  winThreshold={winThreshold}
                  stagedPin={stagedPin}
                  staging={escrowStaging}
                  error={escrowError}
                  onStageEscrow={(amount) => void handleStageEscrow(amount)}
                />

                {activeState &&
                  sessionDifficulty &&
                  isLossStatus(activeState.call_status) && (
                    <PostLossDebrief
                      state={activeState}
                      difficulty={sessionDifficulty}
                      winThreshold={winThreshold}
                      npcCodename={activeChapter.npc_codename}
                      rivalLabel={activeChapter.rival_label}
                      tactics={activeChapter.tactics}
                      busy={busy}
                      onRetry={(tier) => void handleEscalate(tier)}
                    />
                  )}

                {isLive && activeBrief && (
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 border border-crt/30 bg-crt/5 px-3 py-2 font-mono text-[10px] uppercase tracking-[0.12em] text-noir-200">
                    <span className="text-crt">
                      Active File: {activeBrief.case_code}
                    </span>
                    {sessionTierLabel && (
                      <span className="text-noir-400">
                        · {sessionTierLabel}
                      </span>
                    )}
                    <span className="normal-case tracking-normal text-noir-300">
                      — {activeBrief.objective}
                    </span>
                  </div>
                )}

                <section className="border border-noir-600 bg-noir-900/80">
                  <header className="flex flex-wrap items-center justify-between gap-2 border-b border-noir-700 px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <Radio className="h-3.5 w-3.5 text-crt" />
                      <h2 className="font-mono text-[11px] uppercase tracking-[0.2em] text-noir-300">
                        Wiretap Log
                      </h2>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        role="status"
                        className={`inline-flex items-center gap-1.5 border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] ${phaseMeta.tone}`}
                      >
                        <span
                          aria-hidden="true"
                          className={`h-1.5 w-1.5 rounded-full ${phaseMeta.dot}`}
                        />
                        {phaseMeta.label}
                      </span>
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
                        redacted live feed
                      </span>
                    </div>
                  </header>
                  <div
                    ref={wiretapRef}
                    onScroll={handleWiretapScroll}
                    role="log"
                    aria-label="Wiretap transcript log"
                    className="h-64 space-y-2 overflow-y-auto px-4 py-3 font-mono text-xs leading-relaxed sm:h-72"
                  >
                    {visibleTranscript.length === 0 ? (
                      <p className="text-noir-600">
                        Tap standby — intercepted speech, timestamps, and
                        tactical counters stream here.
                      </p>
                    ) : (
                      visibleTranscript.map((entry) => {
                        const roleColor =
                          entry.role === "caller"
                            ? "text-crt"
                            : entry.role === "system"
                              ? "text-gold"
                              : "text-alert";
                        const label =
                          entry.role === "caller"
                            ? "CALLER"
                            : entry.role === "system"
                              ? "SYSTEM"
                              : activeChapter.npc_codename.toUpperCase();
                        const tacticLabel = entry.tactic
                          ? (activeChapter.tactics[entry.tactic]?.name ??
                            titleCase(entry.tactic))
                          : "";
                        return (
                          <div
                            key={entry.id}
                            className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 border-b border-noir-800/70 pb-1.5 last:border-b-0 last:pb-0"
                          >
                            <span className="shrink-0 text-[10px] tabular-nums text-noir-500">
                              {formatTimestamp(entry.timestamp)}
                            </span>
                            <span
                              className={`shrink-0 text-[10px] uppercase tracking-[0.12em] ${roleColor}`}
                            >
                              [{label}]
                            </span>
                            <span className="min-w-0 flex-1 break-words text-noir-100">
                              {entry.text}
                            </span>
                            {tacticLabel && (
                              <span className="shrink-0 border border-noir-700 bg-noir-950/70 px-1.5 py-0.5 text-[10px] text-noir-400">
                                {tacticLabel}
                              </span>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                </section>
              </div>
            </div>

            <div className="mt-4">
              <DecryptTerminal
                key={`${callerId}:${activeChapterId}:${activeState?.call_sid ?? sessionStatus?.call_sid ?? "none"}`}
                callerId={callerId}
                chapterId={activeChapterId}
                artifactLabel={activeChapter.artifact_label}
                matchThreshold={activeChapter.artifact_match_threshold}
                npcCodename={activeChapter.npc_codename}
                unlocked={unlocked}
                alreadyVerified={
                  !activeState &&
                  unlockedFromHistory &&
                  Boolean(sessionStatus?.intel_verified)
                }
                verdictCode={lastVerifiedDossier?.dossier.verdict_code}
                onReopenDossier={
                  lastVerifiedDossier
                    ? () => setDossier(lastVerifiedDossier)
                    : undefined
                }
                onVerified={handleVerified}
              />
            </div>
          </>
        )}
      </main>

      <footer className="relative z-10 border-t border-noir-800 bg-noir-950/80">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-600">
          <span className="flex items-center gap-1.5">
            <BadgeDollarSign className="h-3 w-3" />
            {health
              ? `usage trigger $${health.usage_alert_usd} alert / $${health.usage_kill_switch_usd} kill switch`
              : "usage trigger status unavailable"}
          </span>
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="h-3 w-3" />
            {health
              ? health.enforce_signatures
                ? "signature validation enforced"
                : "signature validation disabled (dev)"
              : "signature status unavailable"}
          </span>
          <span>
            {elapsedSec !== null
              ? `elapsed ${formatDuration(elapsedSec)}`
              : "no active session"}
          </span>
        </div>
      </footer>

      <DossierModal
        result={dossier}
        tactics={activeChapter?.tactics ?? {}}
        relationshipDelta={activeState?.relationship_delta}
        relationshipStageBefore={activeState?.relationship_stage}
        relationshipStageAfter={activeState?.relationship_stage_after}
        knownName={activeState?.known_name}
        nameRemembered={activeState?.name_remembered_this_call}
        onClose={() => setDossier(null)}
        onEscalate={busy ? undefined : handleEscalate}
      />
    </div>
  );
}
