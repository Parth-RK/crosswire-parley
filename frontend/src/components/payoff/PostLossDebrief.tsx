import { ArrowDownLeft, RotateCcw, ShieldAlert } from "lucide-react";

import { DIFFICULTY_ORDER } from "../../hooks/useChapters";
import { percent, titleCase } from "../../services/format";
import type {
  BrokerState,
  Difficulty,
  TacticMetadata,
} from "../../types/broker";

interface PostLossDebriefProps {
  state: BrokerState;
  difficulty: Difficulty;
  winThreshold: number;
  npcCodename: string;
  rivalLabel: string;
  tactics: Record<string, TacticMetadata>;
  busy: boolean;
  onRetry: (tier: Difficulty) => void;
}

const STAGE_LABELS: Record<string, string> = {
  BURNED: "Burned Line",
  SUSPECT: "Flagged",
  STRANGER: "Unknown Caller",
  FAMILIAR: "Known Contact",
  TRUSTED: "Trusted Buyer",
  INNER_CIRCLE: "Regular",
};

function formatTrustDelta(delta: number): string {
  const pct = Math.round(delta * 100);
  return `${pct >= 0 ? "+" : ""}${pct}%`;
}

function getCoaching(
  state: BrokerState,
  npcCodename: string,
  rivalLabel: string,
): { heading: string; advice: string } {
  switch (state.call_status) {
    case "LOST_SUSPICION":
      return {
        heading: `Line burned — ${npcCodename} stopped trusting you`,
        advice:
          state.caller_lies_detected > 0
            ? "Keep one consistent story from turn one; contradictions spike suspicion faster than silence."
            : "Drop hard bluffs and aggressive pressure early. Build credibility with consistent answers before pushing.",
      };
    case "LOST_PATIENCE":
      return {
        heading: `Patience collapsed — ${npcCodename} hung up`,
        advice:
          "Avoid stalling, silence, and vague answers. Give concrete leverage or direct offers each turn to keep momentum.",
      };
    case "LOST_SOLD_TO_RIVAL":
      return {
        heading: `Clock expired — outbid by ${rivalLabel}`,
        advice:
          "Tighten each turn and lead with high-value leverage sooner so you cross the compliance threshold before time runs out.",
      };
    default:
      return {
        heading: "Negotiation ended",
        advice: "Review the final meter snapshot and adjust your opening angle.",
      };
  }
}

export function PostLossDebrief({
  state,
  difficulty,
  winThreshold,
  npcCodename,
  rivalLabel,
  tactics,
  busy,
  onRetry,
}: PostLossDebriefProps) {
  const { heading, advice } = getCoaching(state, npcCodename, rivalLabel);
  const tacticName =
    tactics[state.active_tactic]?.name ?? titleCase(state.active_tactic);
  const tierIdx = DIFFICULTY_ORDER.indexOf(difficulty);
  const lowerTier = tierIdx > 0 ? DIFFICULTY_ORDER[tierIdx - 1] : null;
  const complianceGap = Math.max(
    0,
    percent(winThreshold) - percent(state.compliance),
  );

  return (
    <section
      role="region"
      aria-label="Post-loss debrief"
      className="animate-rise-in border border-alert/60 bg-noir-900/90"
    >
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-alert/35 bg-alert/10 px-4 py-3">
        <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-alert">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>Post-Loss Debrief // {difficulty}</span>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-300 tabular-nums">
          {state.turn_count} turns · {state.caller_lies_detected} lies
          {state.soft_tells ? ` · ${state.soft_tells} tells` : ""}
        </span>
      </header>

      <div className="space-y-4 px-4 py-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-display text-2xl tracking-[0.08em] text-white">
              {heading}
            </h3>
            {state.caller_archetype && state.caller_archetype !== "unknown" && (
              <span className="border border-gold/40 bg-gold/10 px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] text-gold">
                Profile: {titleCase(state.caller_archetype)}
              </span>
            )}
            {typeof state.relationship_delta === "number" && (
              <span
                className={`border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] ${
                  state.relationship_delta >= 0
                    ? "border-crt/40 bg-crt/10 text-crt"
                    : "border-alert/40 bg-alert/10 text-alert"
                }`}
              >
                Trust:{" "}
                {STAGE_LABELS[state.relationship_stage ?? "STRANGER"] ??
                  titleCase(state.relationship_stage ?? "STRANGER")}{" "}
                →{" "}
                {STAGE_LABELS[
                  state.relationship_stage_after ??
                    state.relationship_stage ??
                    "STRANGER"
                ] ??
                  titleCase(
                    state.relationship_stage_after ??
                      state.relationship_stage ??
                      "STRANGER",
                  )}{" "}
                ({formatTrustDelta(state.relationship_delta)})
              </span>
            )}
          </div>
          <p className="mt-1 text-sm leading-relaxed text-noir-300">{advice}</p>
          {state.loss_fallout && (
            <p className="mt-2.5 border-l-2 border-alert bg-noir-950/70 px-3 py-2 text-sm leading-relaxed text-noir-100">
              {state.loss_fallout}
            </p>
          )}
          {state.reason_tags && state.reason_tags.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[10px]">
              {state.reason_tags.map((tag) => (
                <span
                  key={tag}
                  className="border border-noir-700 bg-noir-950/70 px-1.5 py-0.5 text-noir-300"
                >
                  {tag}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="grid grid-cols-2 gap-2 font-mono text-[10px] uppercase tracking-[0.12em] sm:grid-cols-4">
          <div className="border border-noir-700 bg-noir-950/70 px-3 py-2">
            <div className="text-noir-500">Compliance</div>
            <div className="mt-0.5 text-sm tabular-nums text-crt">
              {percent(state.compliance)}%{" "}
              <span className="text-[10px] text-noir-400">
                / {percent(winThreshold)}%
              </span>
            </div>
            {complianceGap > 0 && (
              <div className="text-noir-400">{complianceGap}% short</div>
            )}
          </div>
          <div className="border border-noir-700 bg-noir-950/70 px-3 py-2">
            <div className="text-noir-500">Suspicion</div>
            <div className="mt-0.5 text-sm tabular-nums text-alert">
              {percent(state.suspicion)}%
            </div>
          </div>
          <div className="border border-noir-700 bg-noir-950/70 px-3 py-2">
            <div className="text-noir-500">Patience</div>
            <div className="mt-0.5 text-sm tabular-nums text-gold">
              {percent(state.patience)}%
            </div>
          </div>
          <div className="border border-noir-700 bg-noir-950/70 px-3 py-2">
            <div className="text-noir-500">Last Tactic</div>
            <div className="mt-0.5 truncate text-xs text-noir-100">
              {tacticName}
            </div>
          </div>
        </div>

        {state.contradiction_detail && (
          <p className="border border-alert/40 bg-alert/10 px-3 py-2 font-mono text-[11px] text-alert">
            Contradiction flagged: {state.contradiction_detail}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-noir-700 pt-3">
          {lowerTier && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onRetry(lowerTier)}
              className="inline-flex items-center gap-1.5 border border-noir-600 bg-noir-850 px-3 py-2 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-200 transition hover:border-crt/50 hover:text-crt disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ArrowDownLeft className="h-3.5 w-3.5" />
              Step down to {lowerTier}
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => onRetry(difficulty)}
            className="inline-flex items-center gap-1.5 border border-crt/60 bg-crt/10 px-4 py-2 font-mono text-[10px] uppercase tracking-[0.16em] text-crt transition hover:bg-crt/20 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry {difficulty}
          </button>
        </div>
      </div>
    </section>
  );
}
