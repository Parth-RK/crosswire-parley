import {
  BookOpen,
  Fingerprint,
  ShieldAlert,
  Signal,
  Volume2,
  Wifi,
  WifiOff,
} from "lucide-react";

import type { ChapterSummary, VoiceStatus } from "../../types/broker";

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
  activeChapter: ChapterSummary;
  onSelectChapter: (chapterId: string) => void;
  busy: boolean;
  voiceStatus: VoiceStatus;
  socketConnected: boolean;
}

export function HeaderBar({
  chapters,
  activeChapter,
  onSelectChapter,
  busy,
  voiceStatus,
  socketConnected,
}: HeaderBarProps) {
  const voiceTone =
    voiceStatus === "live"
      ? "border-crt/50 bg-crt/10 text-crt"
      : voiceStatus === "error"
        ? "border-alert/50 bg-alert/10 text-alert"
        : voiceStatus === "idle" || voiceStatus === "ended"
          ? "border-noir-600 bg-noir-800 text-noir-400"
          : "border-gold/50 bg-gold/10 text-gold";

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
                {activeChapter.title.toUpperCase()}
              </div>
              <div className="font-mono text-[9px] uppercase tracking-[0.28em] text-noir-500">
                {activeChapter.subtitle} // v{activeChapter.version}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {chapters.length > 1 ? (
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
              <span className="inline-flex items-center gap-1.5 border border-noir-600 bg-noir-900 px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] text-noir-300">
                <BookOpen className="h-3 w-3 text-crt" />
                CH1: {activeChapter.title}
              </span>
            )}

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
              className={`inline-flex items-center gap-1.5 border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.18em] ${
                socketConnected
                  ? "border-crt/40 bg-crt/[0.06] text-crt/80"
                  : "border-alert/40 bg-alert/10 text-alert"
              }`}
            >
              {socketConnected ? (
                <Wifi className="h-3 w-3" />
              ) : (
                <WifiOff className="h-3 w-3" />
              )}
              {socketConnected ? "state bus live" : "state bus retry"}
            </span>
          </div>
        </div>
      </header>

      <div className="relative z-10 border-b border-noir-800 bg-noir-900/50">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-1 px-4 py-2 font-mono text-[9px] uppercase tracking-[0.22em] text-noir-500">
          <span className="text-crt/70">inbound only</span>
          <span>$25 zero-recharge</span>
          <span>browser voice sdk</span>
          <span>sqlite wal</span>
          <span className="text-alert/80">
            {activeChapter.rival_label} is holding
          </span>
        </div>
      </div>
    </>
  );
}
