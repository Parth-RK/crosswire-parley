import type { LucideIcon } from "lucide-react";
import {
  BrainCircuit,
  Crosshair,
  Eye,
  HeartPulse,
  KeyRound,
} from "lucide-react";

import { percent } from "../../services/format";
import type { BrokerState, TacticMetadata } from "../../types/broker";
import { MemoryFlagsList } from "./MemoryFlagsList";
import { TacticBadge } from "./TacticBadge";

interface MeterProps {
  label: string;
  value: number;
  icon: LucideIcon;
  barClass: string;
  textClass: string;
  hint: string;
  markerAt?: number;
}

function Meter({
  label,
  value,
  icon: Icon,
  barClass,
  textClass,
  hint,
  markerAt,
}: MeterProps) {
  const width = percent(value);
  const markerLeft = markerAt === undefined ? null : percent(markerAt);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <div className="flex items-center gap-2">
          <Icon className={`h-3.5 w-3.5 ${textClass}`} />
          <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-noir-400">
            {label}
          </span>
        </div>
        <span className={`font-mono text-xs tabular-nums ${textClass}`}>
          {width.toString().padStart(2, "0")}%
        </span>
      </div>
      <div className="relative mt-2 h-1.5 overflow-hidden bg-noir-700">
        <div
          className={`h-full transition-all duration-500 ease-out ${barClass}`}
          style={{ width: `${width}%` }}
        />
        {markerLeft !== null && (
          <span
            className="absolute inset-y-0 w-px bg-crt/80"
            style={{ left: `${markerLeft}%` }}
            title={`Win threshold (${markerLeft}%)`}
          />
        )}
      </div>
      <p className="mt-1 font-mono text-[10px] text-noir-500">{hint}</p>
    </div>
  );
}

interface PsychMetersProps {
  state: BrokerState | null;
  winThreshold: number;
  npcCodename: string;
  tactics: Record<string, TacticMetadata>;
}

export function PsychMeters({
  state,
  winThreshold,
  npcCodename,
  tactics,
}: PsychMetersProps) {
  const compliance = state?.compliance ?? 0;
  const suspicion = state?.suspicion ?? 0.1;
  const patience = state?.patience ?? 1;
  const leverage = state?.leverage_exposed ?? 0;
  const flags = state?.memory_flags ?? [];
  const liesDetected = state?.caller_lies_detected ?? 0;
  const winPercent = percent(winThreshold);

  return (
    <section className="border border-noir-600 bg-noir-900/80">
      <header className="flex items-center justify-between border-b border-noir-700 px-4 py-3">
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-4 w-4 text-crt" />
          <h2 className="font-mono text-[11px] uppercase tracking-[0.28em] text-noir-300">
            Psychological State
          </h2>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-noir-500">
          turn {String(state?.turn_count ?? 0).padStart(2, "0")}
        </span>
      </header>

      <div className="space-y-4 px-4 py-4">
        <Meter
          label="Compliance"
          value={compliance}
          icon={Crosshair}
          barClass="bg-crt shadow-[0_0_12px_rgba(88,255,161,0.55)]"
          textClass="text-crt"
          hint={`Cross ${winPercent}% to force RELEASE_INTEL.`}
          markerAt={winThreshold}
        />
        <Meter
          label="Suspicion"
          value={suspicion}
          icon={Eye}
          barClass={
            suspicion >= 0.7
              ? "bg-alert shadow-[0_0_12px_rgba(255,93,93,0.55)]"
              : "bg-orange-400"
          }
          textClass={suspicion >= 0.7 ? "text-alert" : "text-orange-300"}
          hint={`At 100% ${npcCodename} burns the line.`}
        />
        <Meter
          label="Patience"
          value={patience}
          icon={HeartPulse}
          barClass={
            patience <= 0.3
              ? "bg-alert shadow-[0_0_12px_rgba(255,93,93,0.55)]"
              : "bg-gold"
          }
          textClass={patience <= 0.3 ? "text-alert" : "text-gold"}
          hint="Drains every turn you stall or bluff."
        />
        <Meter
          label="Leverage Exposed"
          value={leverage}
          icon={KeyRound}
          barClass="bg-sky-400"
          textClass="text-sky-300"
          hint={`What ${npcCodename} has extracted from you.`}
        />
      </div>

      <TacticBadge
        activeTactic={state?.active_tactic}
        tactics={tactics}
        liesDetected={liesDetected}
      />

      <MemoryFlagsList flags={flags} liesDetected={liesDetected} />
    </section>
  );
}
