import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  BrainCircuit,
  Crosshair,
  Eye,
  HeartPulse,
  KeyRound,
} from "lucide-react";

import { percent, titleCase } from "../../services/format";
import type {
  BrokerState,
  DifficultyMetadata,
  TacticMetadata,
} from "../../types/broker";
import { MemoryFlagsList } from "./MemoryFlagsList";
import { TacticBadge } from "./TacticBadge";

function formatDelta(value: number | undefined): string | null {
  if (value === undefined) return null;
  const pts = Math.round(value * 100);
  if (pts === 0) return null;
  return pts > 0 ? `+${pts}%` : `${pts}%`;
}

interface MeterProps {
  label: string;
  value: number;
  delta?: number;
  positiveIsGood?: boolean;
  icon: LucideIcon;
  barClass: string;
  textClass: string;
  hint: string;
  markerAt?: number;
}

function Meter({
  label,
  value,
  delta,
  positiveIsGood = true,
  icon: Icon,
  barClass,
  textClass,
  hint,
  markerAt,
}: MeterProps) {
  const width = percent(value);
  const markerLeft = markerAt === undefined ? null : percent(markerAt);
  const deltaText = formatDelta(delta);
  const isGood =
    delta !== undefined && (positiveIsGood ? delta > 0 : delta < 0);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <div className="flex items-center gap-2">
          <Icon className={`h-3.5 w-3.5 ${textClass}`} />
          <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-noir-400">
            {label}
          </span>
        </div>
        <div className="flex items-baseline gap-2">
          {deltaText && (
            <span
              className={`font-mono text-[10px] tabular-nums ${
                isGood ? "text-crt" : "text-alert"
              }`}
            >
              {deltaText}
            </span>
          )}
          <span className={`font-mono text-xs tabular-nums ${textClass}`}>
            {width.toString().padStart(2, "0")}%
          </span>
        </div>
      </div>
      <div
        className="relative mt-2 h-1.5 overflow-hidden bg-noir-700"
        role="progressbar"
        aria-label={label}
        aria-valuenow={width}
        aria-valuemin={0}
        aria-valuemax={100}
      >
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
  initialStats?: Pick<
    DifficultyMetadata,
    "compliance" | "suspicion" | "patience"
  >;
  npcCodename: string;
  tactics: Record<string, TacticMetadata>;
}

export function PsychMeters({
  state,
  winThreshold,
  initialStats,
  npcCodename,
  tactics,
}: PsychMetersProps) {
  const compliance = state?.compliance ?? initialStats?.compliance ?? 0;
  const suspicion = state?.suspicion ?? initialStats?.suspicion ?? 0.1;
  const patience = state?.patience ?? initialStats?.patience ?? 1;
  const leverage = state?.leverage_exposed ?? 0;
  const delta = state?.last_delta ?? undefined;
  const flags = state?.memory_flags ?? [];
  const liesDetected = state?.caller_lies_detected ?? 0;
  const winPercent = percent(winThreshold);
  const evalFailed = Boolean(state?.evaluation_failed);

  return (
    <section className="border border-noir-600 bg-noir-900/80">
      <header className="flex items-center justify-between border-b border-noir-700 px-4 py-3">
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-4 w-4 text-crt" />
          <h2 className="font-mono text-[11px] uppercase tracking-[0.22em] text-noir-300">
            Psychological State
          </h2>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
          {state
            ? `turn ${String(state.turn_count).padStart(2, "0")}`
            : "tier baseline"}
        </span>
      </header>

      {evalFailed && (
        <div
          role="status"
          className="flex items-center gap-2 border-b border-gold/50 bg-gold/10 px-4 py-2 font-mono text-[10px] uppercase tracking-[0.12em] text-gold"
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
          Evaluator unavailable — last turn was not scored; meters unchanged.
        </div>
      )}

      {!evalFailed && (state?.last_move || state?.last_intent || state?.last_tone) && (
        <div className="space-y-1.5 border-b border-noir-700/80 bg-noir-950/50 px-4 py-2 font-mono text-[10px] uppercase tracking-[0.14em]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-noir-500">last turn:</span>
            {(state.last_move ?? state.last_intent) && (
              <span className="border border-crt/35 bg-crt/10 px-1.5 py-0.5 text-crt">
                {titleCase((state.last_move ?? state.last_intent) as string)}
              </span>
            )}
            {state.last_tone && (
              <span className="border border-noir-600 bg-noir-800 px-1.5 py-0.5 text-noir-300">
                tone {titleCase(state.last_tone)}
              </span>
            )}
            {state.caller_archetype && state.caller_archetype !== "unknown" && (
              <span className="border border-gold/40 bg-gold/10 px-1.5 py-0.5 text-gold">
                {titleCase(state.caller_archetype)}
              </span>
            )}
          </div>
          {state.reason_tags && state.reason_tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 normal-case tracking-normal">
              {state.reason_tags.map((tag) => (
                <span
                  key={tag}
                  className="border border-noir-700 bg-noir-900 px-1.5 py-0.5 text-[10px] text-noir-300"
                >
                  {tag}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="space-y-4 px-4 py-4">
        <Meter
          label="Compliance"
          value={compliance}
          delta={delta?.compliance}
          positiveIsGood
          icon={Crosshair}
          barClass="bg-crt shadow-[0_0_12px_rgba(88,255,161,0.55)]"
          textClass="text-crt"
          hint={`Cross ${winPercent}% to unlock the intel.`}
          markerAt={winThreshold}
        />
        <Meter
          label="Suspicion"
          value={suspicion}
          delta={delta?.suspicion}
          positiveIsGood={false}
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
          delta={delta?.patience}
          positiveIsGood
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
          delta={delta?.leverage_exposed}
          positiveIsGood={false}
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

      <MemoryFlagsList
        flags={flags}
        entries={state?.memory_entries}
        liesDetected={liesDetected}
        contradictionDetail={state?.contradiction_detail}
      />
    </section>
  );
}
