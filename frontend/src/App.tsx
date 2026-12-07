import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BadgeDollarSign,
  Headphones,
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
import { useTwilioVoice } from "./hooks/useTwilioVoice";
import { formatDuration, titleCase } from "./services/format";
import type { CallStatus, Difficulty, VerifyIntelResult } from "./types/broker";

function shortIdentity(value: string): string {
  if (value.length <= 30) return value;
  return `${value.slice(0, 14)}…${value.slice(-10)}`;
}

function callStatusLabel(status: CallStatus | undefined): string {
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
      return "OUTBID BY LINE TWO";
    default:
      return titleCase(status);
  }
}

export default function App() {
  const { callerId, rotateCallerId } = useCallerId();
  const { chapters, activeChapter, activeChapterId, setActiveChapterId } =
    useChapters();
  const [difficulty, setDifficulty] = useState<Difficulty>("MEDIUM");
  const [dossier, setDossier] = useState<VerifyIntelResult | null>(null);

  const voice = useTwilioVoice(callerId);
  const socket = useBrokerSocket(callerId);
  const wiretapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = wiretapRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [socket.transcript.length]);

  const state = socket.state;
  const busy =
    voice.status === "requesting-token" ||
    voice.status === "registering" ||
    voice.status === "dialing" ||
    voice.status === "live";
  const isLive = voice.status === "live";

  const tierMeta = activeChapter.difficulties[difficulty];
  const totalSeconds = tierMeta.time_limit_sec;
  const winThreshold = tierMeta.win_threshold;
  const unlocked =
    Boolean(state?.intel_released) || state?.call_status === "WON";

  const handleStart = useCallback(async () => {
    setDossier(null);
    await voice.start(difficulty, activeChapterId);
  }, [difficulty, activeChapterId, voice]);

  const handleNewIdentity = useCallback(() => {
    if (busy) return;
    setDossier(null);
    rotateCallerId();
  }, [busy, rotateCallerId]);

  const handleVerified = useCallback((result: VerifyIntelResult) => {
    setDossier(result);
  }, []);

  const handleEscalate = useCallback(
    async (nextTier: Difficulty) => {
      setDifficulty(nextTier);
      setDossier(null);
      await voice.start(nextTier, activeChapterId);
    },
    [activeChapterId, voice],
  );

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
        socketConnected={socket.connected}
      />

      <main className="relative z-10 mx-auto max-w-6xl px-4 pb-14 pt-6">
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
                  value={difficulty}
                  difficulties={activeChapter.difficulties}
                  onChange={setDifficulty}
                  disabled={busy}
                />

                <CallControls
                  busy={busy}
                  isLive={isLive}
                  isMuted={voice.isMuted}
                  turnCount={state?.turn_count ?? 0}
                  liesDetected={state?.caller_lies_detected ?? 0}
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
                        state?.call_status && state.call_status !== "ACTIVE"
                          ? "text-alert"
                          : "text-noir-300"
                      }
                    >
                      {callStatusLabel(state?.call_status)}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
                    <span className="flex items-center gap-1.5">
                      <Lock className="h-3 w-3" /> call sid
                    </span>
                    <span className="truncate text-noir-400">
                      {voice.callSid ?? state?.call_sid ?? "—"}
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
                      Browser calls need TWILIO_ACCOUNT_SID, TWILIO_API_KEY_*
                      and TWILIO_TWIML_APP_SID. For a $0 dry run, use the CLI
                      harness.
                    </p>
                  </div>
                )}

                {state?.call_status && state.call_status !== "ACTIVE" && (
                  <div className="flex items-center gap-2 border border-alert/40 bg-alert/10 px-3 py-2 font-mono text-[11px] uppercase tracking-[0.16em] text-alert">
                    <ShieldAlert className="h-4 w-4" />
                    {callStatusLabel(state.call_status)}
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
              seconds={state?.time_remaining_sec}
              totalSeconds={totalSeconds}
              running={isLive}
              connected={socket.connected}
              callStatus={state?.call_status}
              npcCodename={activeChapter.npc_codename}
              rivalLabel={activeChapter.rival_label}
            />
            <PsychMeters
              state={state}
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
                {socket.transcript.length === 0 ? (
                  <p className="text-noir-600">
                    Tap standby — intercepted speech and interruptions stream here.
                  </p>
                ) : (
                  socket.transcript.map((entry) => {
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
                      <div key={entry.id} className="flex items-baseline gap-2">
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
            callerId={callerId}
            chapterId={activeChapterId}
            artifactLabel={activeChapter.artifact_label}
            matchThreshold={activeChapter.artifact_match_threshold}
            npcCodename={activeChapter.npc_codename}
            unlocked={unlocked}
            onVerified={handleVerified}
          />
        </div>
      </main>

      <footer className="relative z-10 border-t border-noir-800 bg-noir-950/80">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 font-mono text-[9px] uppercase tracking-[0.2em] text-noir-600">
          <span className="flex items-center gap-1.5">
            <BadgeDollarSign className="h-3 w-3" />
            usage trigger $10 alert / $18 kill switch
          </span>
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="h-3 w-3" />
            signature validated websockets
          </span>
          <span>
            {state
              ? `elapsed ${formatDuration(totalSeconds - (state.time_remaining_sec ?? 0))}`
              : "no active session"}
          </span>
        </div>
      </footer>

      <DossierModal
        result={dossier}
        tactics={activeChapter.tactics}
        onClose={() => setDossier(null)}
        onEscalate={handleEscalate}
      />
    </div>
  );
}
