import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BadgeDollarSign,
  Headphones,
  Loader2,
  Lock,
  PhoneCall,
  Radio,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

import { AuctionTimer } from "./components/dialer/AuctionTimer";
import { CallControls } from "./components/dialer/CallControls";
import { DifficultySelector } from "./components/dialer/DifficultySelector";
import { HeaderBar } from "./components/layout/HeaderBar";
import { DecryptTerminal } from "./components/payoff/DecryptTerminal";
import { DossierModal } from "./components/payoff/DossierModal";
import { PsychMeters } from "./components/telemetry/PsychMeters";
import { useBrokerSocket } from "./hooks/useBrokerSocket";
import { useCallerId } from "./hooks/useCallerId";
import { useChapters } from "./hooks/useChapters";
import { useHealth } from "./hooks/useHealth";
import { useTwilioVoice } from "./hooks/useTwilioVoice";
import { fetchSessionStatus } from "./services/api";
import { formatDuration, titleCase } from "./services/format";
import type {
  CallStatus,
  Difficulty,
  SessionStatusResponse,
  VerifyIntelResult,
} from "./types/broker";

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
  const { callerId, rotateCallerId } = useCallerId();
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
  const [dossier, setDossier] = useState<VerifyIntelResult | null>(null);
  const [sessionStatus, setSessionStatus] =
    useState<SessionStatusResponse | null>(null);

  const voice = useTwilioVoice(callerId);
  const socket = useBrokerSocket(callerId, voice.uiToken);
  const wiretapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = wiretapRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [socket.transcript.length]);

  useEffect(() => {
    if (!activeChapter) return;
    setDifficulty((current) =>
      current && activeChapter.difficulties[current]
        ? current
        : activeChapter.default_difficulty,
    );
    setDossier(null);
  }, [activeChapterId, activeChapter]);

  const activeState =
    socket.state &&
    activeChapterId &&
    socket.state.chapter_id === activeChapterId
      ? socket.state
      : null;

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
  const effectiveTotalSeconds =
    activeState && activeState.time_limit_sec > 0
      ? activeState.time_limit_sec
      : (tierMeta?.time_limit_sec ?? 0);
  const winThreshold = tierMeta?.win_threshold ?? 0;

  const unlockedFromLive =
    Boolean(activeState?.intel_released) || activeState?.call_status === "WON";
  const unlockedFromHistory =
    Boolean(sessionStatus?.has_released_session) &&
    sessionStatus?.chapter_id === activeChapterId &&
    Boolean(sessionStatus?.intel_released);
  const unlocked = unlockedFromLive || unlockedFromHistory;

  const handleStart = useCallback(async () => {
    if (!activeChapterId || !selectedDifficulty) return;
    setDossier(null);
    await voice.start(selectedDifficulty, activeChapterId);
  }, [selectedDifficulty, activeChapterId, voice]);

  const handleNewIdentity = useCallback(() => {
    if (busy) return;
    setDossier(null);
    setSessionStatus(null);
    rotateCallerId();
  }, [busy, rotateCallerId]);

  const handleVerified = useCallback((result: VerifyIntelResult) => {
    setDossier(result);
    setSessionStatus((prev) =>
      prev ? { ...prev, intel_verified: true } : prev,
    );
  }, []);

  const handleEscalate = useCallback(
    async (nextTier: Difficulty) => {
      if (!activeChapterId || busy) return;
      setDifficulty(nextTier);
      setDossier(null);
      await voice.start(nextTier, activeChapterId);
    },
    [activeChapterId, busy, voice],
  );

  const visibleTranscript = activeState ? socket.transcript : [];
  const elapsedSec = activeState
    ? Math.max(0, effectiveTotalSeconds - activeState.time_remaining_sec)
    : null;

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
                      <h2 className="font-mono text-[11px] uppercase tracking-[0.28em] text-noir-300">
                        Dialer
                      </h2>
                    </div>
                    <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-noir-500">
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
                        <p className="mt-1 pl-6 font-mono text-[10px] leading-relaxed text-alert/70">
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
                  <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.24em] text-noir-500">
                    <ShieldCheck className="h-3.5 w-3.5 text-crt/70" />
                    counter-intel brief
                  </div>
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
                  <div className="mt-3 flex items-center justify-between border-t border-noir-800 pt-3">
                    <span className="font-mono text-[9px] uppercase tracking-[0.2em] text-noir-600">
                      caller memory persists in sqlite
                    </span>
                    <button
                      type="button"
                      onClick={handleNewIdentity}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 font-mono text-[9px] uppercase tracking-[0.16em] text-noir-500 transition hover:text-crt disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <RefreshCcw className="h-3 w-3" />
                      new identity
                    </button>
                  </div>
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
                  npcCodename={activeChapter.npc_codename}
                  tactics={activeChapter.tactics}
                />

                <section className="border border-noir-600 bg-noir-900/80">
                  <header className="flex items-center justify-between border-b border-noir-700 px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <Radio className="h-3.5 w-3.5 text-crt" />
                      <h2 className="font-mono text-[10px] uppercase tracking-[0.26em] text-noir-300">
                        Wiretap Log
                      </h2>
                    </div>
                    <span className="font-mono text-[9px] uppercase tracking-[0.18em] text-noir-500">
                      redacted live feed
                    </span>
                  </header>
                  <div
                    ref={wiretapRef}
                    className="h-28 space-y-1.5 overflow-y-auto px-4 py-2.5 font-mono text-[11px] leading-snug"
                  >
                    {visibleTranscript.length === 0 ? (
                      <p className="text-noir-600">
                        Tap standby — intercepted speech and interruptions
                        stream here.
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
                        return (
                          <div
                            key={entry.id}
                            className="flex items-baseline gap-2"
                          >
                            <span
                              className={`shrink-0 text-[9px] uppercase tracking-[0.14em] ${roleColor}`}
                            >
                              [{label}]
                            </span>
                            <span className="min-w-0 flex-1 break-words text-noir-200">
                              {entry.text}
                            </span>
                            {entry.tactic && (
                              <span className="shrink-0 text-[9px] uppercase tracking-[0.12em] text-noir-600">
                                {entry.tactic}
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
                key={`${callerId}:${activeChapterId}`}
                callerId={callerId}
                chapterId={activeChapterId}
                artifactLabel={activeChapter.artifact_label}
                matchThreshold={activeChapter.artifact_match_threshold}
                npcCodename={activeChapter.npc_codename}
                unlocked={unlocked}
                alreadyVerified={
                  unlockedFromHistory && Boolean(sessionStatus?.intel_verified)
                }
                onVerified={handleVerified}
              />
            </div>
          </>
        )}
      </main>

      <footer className="relative z-10 border-t border-noir-800 bg-noir-950/80">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 font-mono text-[9px] uppercase tracking-[0.2em] text-noir-600">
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
        onClose={() => setDossier(null)}
        onEscalate={busy ? undefined : handleEscalate}
      />
    </div>
  );
}
