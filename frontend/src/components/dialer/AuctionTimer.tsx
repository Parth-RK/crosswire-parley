import { useEffect, useMemo, useState } from "react";
import { AlarmClock, Hourglass, Radio } from "lucide-react";

import { formatDuration } from "../../services/format";
import type { CallStatus, SocketStatus } from "../../types/broker";

const RADIUS = 44;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

interface AuctionTimerProps {
  seconds: number | undefined;
  totalSeconds: number;
  running: boolean;
  socketStatus: SocketStatus;
  modeLabel: string;
  callStatus: CallStatus | undefined;
  npcCodename: string;
  rivalLabel: string;
}

function statusLabel(
  callStatus: CallStatus | undefined,
  running: boolean,
): string {
  if (!running) return "STANDBY";
  if (!callStatus || callStatus === "ACTIVE") return "AUCTION OPEN";
  switch (callStatus) {
    case "WON":
      return "DEAL CLOSED";
    case "LOST_SUSPICION":
      return "LINE BURNED";
    case "LOST_PATIENCE":
      return "PATIENCE GONE";
    case "LOST_SOLD_TO_RIVAL":
      return "SOLD TO RIVAL";
    default:
      return "AUCTION CLOSED";
  }
}

export function AuctionTimer({
  seconds,
  totalSeconds,
  running,
  socketStatus,
  modeLabel,
  callStatus,
  npcCodename,
  rivalLabel,
}: AuctionTimerProps) {
  const fallback = Math.min(totalSeconds, seconds ?? totalSeconds);
  const [remaining, setRemaining] = useState(fallback);

  useEffect(() => {
    setRemaining(Math.min(totalSeconds, Math.max(0, seconds ?? totalSeconds)));
  }, [seconds, totalSeconds]);

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => {
      setRemaining((current) => Math.max(0, current - 1));
    }, 1000);
    return () => {
      window.clearInterval(id);
    };
  }, [running]);

  const progress = useMemo(() => {
    if (totalSeconds <= 0) return 0;
    return Math.min(1, Math.max(0, remaining / totalSeconds));
  }, [remaining, totalSeconds]);

  const critical = remaining < 60;
  const warning = remaining < 120;
  const ringClass = critical
    ? "stroke-alert"
    : warning
      ? "stroke-gold"
      : "stroke-crt";
  const textClass = critical
    ? "text-alert"
    : warning
      ? "text-gold"
      : "text-crt";

  return (
    <section
      className={`relative overflow-hidden border bg-noir-900/80 ${
        critical && running
          ? "animate-pulse-red border-alert/60"
          : "border-noir-600"
      }`}
    >
      <div className="flex items-center justify-between border-b border-noir-700 px-4 py-3">
        <div className="flex items-center gap-2">
          <AlarmClock className="h-4 w-4 text-crt" />
          <h2 className="font-mono text-[11px] uppercase tracking-[0.28em] text-noir-300">
            Auction Clock
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <Radio
            className={`h-3 w-3 ${
              socketStatus === "live"
                ? "text-crt"
                : socketStatus === "auth-error"
                  ? "text-alert"
                  : socketStatus === "connecting" || socketStatus === "retrying"
                    ? "text-gold"
                    : "text-noir-500"
            }`}
          />
          <span
            className={`font-mono text-[10px] uppercase tracking-[0.18em] ${
              socketStatus === "auth-error"
                ? "text-alert"
                : socketStatus === "connecting" || socketStatus === "retrying"
                  ? "text-gold"
                  : "text-noir-500"
            }`}
          >
            {socketStatus === "live"
              ? "sync"
              : socketStatus === "auth-error"
                ? "auth error"
                : socketStatus === "connecting" || socketStatus === "retrying"
                  ? "retrying"
                  : "standby"}
          </span>
        </div>
      </div>

      <div className="flex items-center gap-5 px-4 py-5">
        <div className="relative h-28 w-28 shrink-0">
          <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
            <circle
              cx="50"
              cy="50"
              r={RADIUS}
              className="fill-none stroke-noir-700"
              strokeWidth="6"
            />
            <circle
              cx="50"
              cy="50"
              r={RADIUS}
              className={`fill-none ${ringClass} transition-all duration-700 ease-linear ${
                critical && running ? "animate-pulse" : ""
              }`}
              strokeWidth="6"
              strokeLinecap="square"
              strokeDasharray={CIRCUMFERENCE}
              strokeDashoffset={CIRCUMFERENCE * (1 - progress)}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span
              className={`font-display text-3xl leading-none tracking-widest tabular-nums ${textClass}`}
            >
              {formatDuration(remaining)}
            </span>
            <span className="mt-1 font-mono text-[9px] uppercase tracking-[0.2em] text-noir-500">
              remaining
            </span>
          </div>
        </div>

        <div className="min-w-0 flex-1">
          <div
            className={`flex items-center gap-2 font-mono text-xs uppercase tracking-[0.2em] ${
              callStatus && callStatus !== "ACTIVE"
                ? "text-alert"
                : running
                  ? "text-crt"
                  : "text-noir-500"
            }`}
          >
            <Hourglass className="h-3.5 w-3.5" />
            {statusLabel(callStatus, running)}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-noir-300">
            {critical && running
              ? `${rivalLabel} is moving. Close the deal or lose the artifact.`
              : warning && running
                ? "The window is closing. Every stall costs patience."
                : `${npcCodename} controls the clock. You control the pressure.`}
          </p>
          <div className="mt-3 grid grid-cols-3 gap-2 font-mono text-[10px] uppercase tracking-[0.14em]">
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">window</div>
              <div className="text-noir-200">{formatDuration(totalSeconds)}</div>
            </div>
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">mode</div>
              <div className="text-noir-200">{modeLabel}</div>
            </div>
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">fuse</div>
              <div className={critical ? "text-alert" : "text-noir-200"}>
                {critical ? "lit" : "cold"}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
