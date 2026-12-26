import { useState } from "react";
import {
  Grid3X3,
  Hash,
  Loader2,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
} from "lucide-react";

interface CallControlsProps {
  busy: boolean;
  isLive: boolean;
  isMuted: boolean;
  turnCount: number;
  liesDetected: number;
  onStart: () => void;
  onHangup: () => void;
  onToggleMute: () => void;
  onSendDtmf: (digit: string) => void;
}

const PRIMARY_DTMF_KEYS = ["*", "#"] as const;
const DIGIT_DTMF_KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"] as const;

export function CallControls({
  busy,
  isLive,
  isMuted,
  turnCount,
  liesDetected,
  onStart,
  onHangup,
  onToggleMute,
  onSendDtmf,
}: CallControlsProps) {
  const [keypadOpen, setKeypadOpen] = useState(false);

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={onStart}
          disabled={busy}
          className="inline-flex items-center justify-center gap-2 border border-crt/60 bg-crt/10 px-4 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-crt transition hover:bg-crt/20 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy && !isLive ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <PhoneCall className="h-4 w-4" />
          )}
          {busy ? "line engaged" : "start interrogation"}
        </button>
        <button
          type="button"
          onClick={onHangup}
          disabled={!busy}
          className="inline-flex items-center justify-center gap-2 border border-alert/50 bg-alert/10 px-4 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-alert transition hover:bg-alert/20 disabled:cursor-not-allowed disabled:opacity-30"
        >
          <PhoneOff className="h-4 w-4" />
          end line
        </button>
      </div>

      <div className="grid grid-cols-4 gap-2">
        <button
          type="button"
          onClick={onToggleMute}
          disabled={!isLive}
          className={`col-span-2 inline-flex items-center justify-center gap-2 border px-3 py-2 font-mono text-[10px] uppercase tracking-[0.16em] transition disabled:cursor-not-allowed disabled:opacity-30 ${
            isMuted
              ? "border-gold/60 bg-gold/10 text-gold"
              : "border-noir-600 bg-noir-850 text-noir-300 hover:border-noir-500"
          }`}
        >
          {isMuted ? (
            <MicOff className="h-3.5 w-3.5" />
          ) : (
            <Mic className="h-3.5 w-3.5" />
          )}
          {isMuted ? "unmute" : "mute"}
        </button>

        <div className="flex flex-col items-center justify-center border border-noir-700 bg-noir-950/60 px-2 py-1.5">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
            turn
          </span>
          <span className="font-display text-lg leading-none tracking-wider tabular-nums text-white">
            {String(turnCount).padStart(2, "0")}
          </span>
        </div>

        <div className="flex flex-col items-center justify-center border border-noir-700 bg-noir-950/60 px-2 py-1.5">
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
            lies
          </span>
          <span className="font-display text-lg leading-none tracking-wider tabular-nums text-alert">
            {String(liesDetected).padStart(2, "0")}
          </span>
        </div>
      </div>

      <div className="border border-noir-800 bg-noir-950/40 px-3 py-2">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
            <Hash className="h-3 w-3" /> dtmf probe
          </span>
          <div className="flex items-center gap-1.5">
            {PRIMARY_DTMF_KEYS.map((digit) => (
              <button
                key={digit}
                type="button"
                disabled={!isLive}
                onClick={() => onSendDtmf(digit)}
                className="border border-noir-600 bg-noir-850 px-2.5 py-1 font-mono text-xs text-noir-300 transition hover:border-crt/50 hover:text-crt disabled:cursor-not-allowed disabled:opacity-30"
                aria-label={`Send DTMF ${digit}`}
              >
                {digit}
              </button>
            ))}
            <button
              type="button"
              aria-expanded={keypadOpen}
              aria-controls="dtmf-digit-keypad"
              aria-label="Toggle DTMF 0 to 9 keypad"
              onClick={() => setKeypadOpen((open) => !open)}
              className={`inline-flex items-center gap-1 border px-2 py-1 font-mono text-[10px] uppercase tracking-[0.12em] transition ${
                keypadOpen
                  ? "border-crt/60 bg-crt/10 text-crt"
                  : "border-noir-600 bg-noir-850 text-noir-300 hover:border-crt/50 hover:text-crt"
              }`}
            >
              <Grid3X3 className="h-3 w-3" />
              0–9
            </button>
          </div>
        </div>

        {keypadOpen && (
          <div
            id="dtmf-digit-keypad"
            role="group"
            aria-label="DTMF digit keypad"
            className="mt-2 grid grid-cols-5 gap-1.5 border-t border-noir-800 pt-2"
          >
            {DIGIT_DTMF_KEYS.map((digit) => (
              <button
                key={digit}
                type="button"
                disabled={!isLive}
                onClick={() => onSendDtmf(digit)}
                aria-label={`Send DTMF ${digit}`}
                className="border border-noir-600 bg-noir-850 py-1.5 font-mono text-xs tabular-nums text-noir-200 transition hover:border-crt/50 hover:text-crt disabled:cursor-not-allowed disabled:opacity-30"
              >
                {digit}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
