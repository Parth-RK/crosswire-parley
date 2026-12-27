import { useEffect, useMemo, useRef, useState } from "react";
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
  const synced = Math.min(totalSeconds, Math.max(0, seconds ?? totalSeconds));
  const [tick, setTick] = useState({ synced, totalSeconds, elapsed: 0 });
  const elapsed =
    tick.synced === synced && tick.totalSeconds === totalSeconds
      ? tick.elapsed
      : 0;
  const remaining = Math.max(0, synced - elapsed);
  const [announcement, setAnnouncement] = useState("");
  const announcedRef = useRef<"none" | "warning" | "critical">("none");
  const active = running && (!callStatus || callStatus === "ACTIVE");

  useEffect(() => {
    if (!active) {
      setTick((current) =>
        current.elapsed === 0 ? current : { synced, totalSeconds, elapsed: 0 },
      );
      return;
    }
    const id = window.setInterval(() => {
      setTick((current) =>
        current.synced === synced && current.totalSeconds === totalSeconds
          ? { ...current, elapsed: current.elapsed + 1 }
          : { synced, totalSeconds, elapsed: 1 },
      );
    }, 1000);
    return () => {
      window.clearInterval(id);
    };
  }, [active, synced, totalSeconds]);

  const progress = useMemo(() => {
    if (totalSeconds <= 0) return 0;
    return Math.min(1, Math.max(0, remaining / totalSeconds));
  }, [remaining, totalSeconds]);

  const critical = remaining < 60;
  const warning = remaining < 120;

  useEffect(() => {
    if (!active) {
      announcedRef.current = "none";
      setAnnouncement("");
      return;
    }
    if (!warning) {
      announcedRef.current = "none";
      setAnnouncement("");
      return;
    }
    if (critical && announcedRef.current !== "critical") {
      announcedRef.current = "critical";
      setAnnouncement(
        `Warning: under one minute remaining. ${rivalLabel} is moving.`,
      );
    } else if (!critical && announcedRef.current === "none") {
      announcedRef.current = "warning";
      setAnnouncement("Under two minutes remaining on the auction clock.");
    } else if (!critical && announcedRef.current === "critical") {
      announcedRef.current = "warning";
    }
  }, [active, warning, critical, rivalLabel]);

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
  const currentStatus = statusLabel(callStatus, running);

  return (
    <section
      className={`relative overflow-hidden border bg-noir-900/80 ${
        critical && active
          ? "animate-pulse-red border-alert/60"
          : "border-noir-600"
      }`}
    >
      <div className="sr-only" role="status">
        {announcement}
      </div>
      <div className="flex items-center justify-between border-b border-noir-700 px-4 py-3">
        <div className="flex items-center gap-2">
          <AlarmClock className="h-4 w-4 text-crt" />
          <h2 className="font-mono text-[11px] uppercase tracking-[0.22em] text-noir-300">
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
            className={`font-mono text-[10px] uppercase tracking-[0.16em] ${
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
        <div
          className="relative h-28 w-28 shrink-0"
          role="timer"
          aria-label={`Auction timer: ${formatDuration(remaining)} remaining, ${currentStatus}`}
        >
          <svg
            viewBox="0 0 100 100"
            className="h-full w-full -rotate-90"
            aria-hidden="true"
          >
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
                critical && active ? "animate-pulse" : ""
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
            <span className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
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
            {currentStatus}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-noir-300">
            {critical && active
              ? `${rivalLabel} is moving. Close the deal or lose the artifact.`
              : warning && active
                ? "The window is closing. Every stall costs patience."
                : `${npcCodename} controls the clock. You control the pressure.`}
          </p>
          <div className="mt-3 grid grid-cols-3 gap-2 font-mono text-[10px] uppercase tracking-[0.14em]">
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">window</div>
              <div className="tabular-nums text-noir-200">{formatDuration(totalSeconds)}</div>
            </div>
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">mode</div>
              <div className="text-noir-200">{modeLabel}</div>
            </div>
            <div className="border border-noir-700 bg-noir-950/60 px-2 py-1.5">
              <div className="text-noir-500">fuse</div>
              <div className={critical && active ? "text-alert" : "text-noir-200"}>
                {critical && active ? "lit" : "cold"}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
