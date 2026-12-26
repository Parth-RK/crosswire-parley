import {
  BookOpen,
  Fingerprint,
  ShieldAlert,
  Signal,
  Volume2,
  Wifi,
  WifiOff,
} from "lucide-react";

import type {
  ChapterSummary,
  HealthResponse,
  SocketStatus,
  VoiceStatus,
} from "../../types/broker";

const VOICE_STATUS_LABEL: Record<VoiceStatus, string> = {
  idle: "LINE COLD",
  "requesting-token": "REQUESTING TOKEN",
  registering: "REGISTERING",
  dialing: "DIALING",
  live: "LINE LIVE",
  ended: "LINE CLOSED",
  error: "VOICE ERROR",
};

interface HeaderBarProps {
  chapters: ChapterSummary[];
  activeChapter: ChapterSummary | null;
  onSelectChapter: (chapterId: string) => void;
  busy: boolean;
  voiceStatus: VoiceStatus;
  socketStatus: SocketStatus;
  reconnectCount: number;
  health: HealthResponse | null;
  healthError: string | null;
}

export function HeaderBar({
  chapters,
  activeChapter,
  onSelectChapter,
  busy,
  voiceStatus,
  socketStatus,
  reconnectCount,
  health,
  healthError,
}: HeaderBarProps) {
  const voiceTone =
    voiceStatus === "live"
      ? "border-crt/50 bg-crt/10 text-crt"
      : voiceStatus === "error"
        ? "border-alert/50 bg-alert/10 text-alert"
        : voiceStatus === "idle" || voiceStatus === "ended"
          ? "border-noir-600 bg-noir-800 text-noir-400"
          : "border-gold/50 bg-gold/10 text-gold";

  const socketTone =
    socketStatus === "live"
      ? "border-crt/40 bg-crt/[0.06] text-crt/80"
      : socketStatus === "auth-error"
        ? "border-alert/50 bg-alert/10 text-alert"
        : socketStatus === "retrying"
          ? "border-gold/50 bg-gold/10 text-gold"
          : "border-noir-600 bg-noir-800 text-noir-400";

  const socketLabel =
    socketStatus === "live"
      ? "state bus live"
      : socketStatus === "connecting"
        ? "state bus connecting"
        : socketStatus === "retrying"
          ? `state bus retry #${reconnectCount}`
          : socketStatus === "auth-error"
            ? "state bus auth error"
            : "state bus standby";

  const title = activeChapter
    ? activeChapter.title.toUpperCase()
    : "OFFLINE";
  const subtitle = activeChapter
    ? `${activeChapter.subtitle} // v${activeChapter.version}`
    : "awaiting chapter catalog";

  return (
    <>
      <header className="relative z-10 border-b border-noir-700/80 bg-noir-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center border border-crt/40 bg-crt/10 shadow-crt">
              <Fingerprint className="h-4 w-4 text-crt" />
            </div>
            <div>
              <div className="animate-flicker font-display text-2xl leading-none tracking-[0.18em] text-white">
                {title}
              </div>
              <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-noir-500">
                {subtitle}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {activeChapter &&
              (chapters.length > 1 ? (
                <label className="inline-flex items-center gap-2 border border-noir-600 bg-noir-900 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-300">
                  <BookOpen className="h-3 w-3 text-crt" />
                  <select
                    aria-label="Select chapter"
                    value={activeChapter.chapter_id}
                    disabled={busy}
                    onChange={(e) => onSelectChapter(e.target.value)}
                    className="bg-transparent text-noir-200 focus:outline-none disabled:opacity-50"
                  >
                    {chapters.map((ch) => (
                      <option
                        key={ch.chapter_id}
                        value={ch.chapter_id}
                        className="bg-noir-900 text-noir-200"
                      >
                        {ch.title}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <span className="inline-flex items-center gap-1.5 border border-noir-600 bg-noir-900 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.14em] text-noir-300">
                  <BookOpen className="h-3 w-3 text-crt" />
                  {activeChapter.title} · v{activeChapter.version}
                </span>
              ))}

            <span
              className={`inline-flex items-center gap-1.5 border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] ${voiceTone}`}
            >
              {voiceStatus === "live" ? (
                <Signal className="h-3 w-3" />
              ) : voiceStatus === "error" ? (
                <ShieldAlert className="h-3 w-3" />
              ) : (
                <Volume2 className="h-3 w-3" />
              )}
              {VOICE_STATUS_LABEL[voiceStatus]}
            </span>

            <span
              className={`inline-flex items-center gap-1.5 border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] ${socketTone}`}
            >
              {socketStatus === "live" ? (
                <Wifi className="h-3 w-3" />
              ) : (
                <WifiOff className="h-3 w-3" />
              )}
              {socketLabel}
            </span>
          </div>
        </div>
      </header>

      <div className="relative z-10 border-b border-noir-800 bg-noir-900/50">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
          {health ? (
            <>
              <span className={health.kill_switch ? "text-alert" : "text-crt/80"}>
                {health.kill_switch ? "kill switch active" : "service online"}
              </span>
              <span>active calls: {health.active_calls}</span>
              <span className={health.twilio_configured ? "text-crt/80" : "text-gold"}>
                {health.twilio_configured
                  ? "twilio configured"
                  : "twilio unconfigured"}
              </span>
              <span className={health.enforce_signatures ? "text-crt/80" : "text-gold"}>
                {health.enforce_signatures
                  ? "signatures enforced"
                  : "signatures off (dev)"}
              </span>
              <span>
                caps: ${health.usage_alert_usd} alert / ${health.usage_kill_switch_usd} kill
              </span>
            </>
          ) : (
            <span className={healthError ? "text-alert" : "text-noir-500"}>
              {healthError
                ? `health unreachable (${healthError})`
                : "checking server health..."}
            </span>
          )}
          {activeChapter && (
            <span className="text-alert">
              {activeChapter.rival_label} is holding
            </span>
          )}
        </div>
      </div>
    </>
  );
}
