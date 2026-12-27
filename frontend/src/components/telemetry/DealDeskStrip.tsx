import { CheckCircle2, Lock, ShieldCheck } from "lucide-react";

import type { BrokerState } from "../../types/broker";

function fmtUsd(value: number | undefined): string {
  if (!value || value <= 0) return "$0";
  if (value >= 1_000_000) {
    const m = (value / 1_000_000).toFixed(1).replace(/\.0$/, "");
    return `$${m}M`;
  }
  if (value >= 1_000) {
    return `$${Math.round(value / 1_000)}K`;
  }
  return `$${value}`;
}

interface DealDeskStripProps {
  state: BrokerState | null;
  winThreshold: number;
  stagedPin: string | null;
  staging: boolean;
  error: string | null;
  onStageEscrow: (amountUsd: number) => void;
}

export function DealDeskStrip({
  state,
  winThreshold,
  stagedPin,
  staging,
  error,
  onStageEscrow,
}: DealDeskStripProps) {
  if (!state || !state.caller_budget_cap_usd) return null;

  const budgetCap = state.caller_budget_cap_usd;
  const ask = state.broker_current_ask_usd ?? 0;
  const rivalBand = state.rival_bid_band || "—";
  const offer = state.quoted_offer_usd ?? 0;
  const staged = state.escrow_staged_usd ?? 0;
  const required = state.required_earnest_usd ?? 0;
  const shortfall = Math.max(0, required - staged);
  const remainingBudget = Math.max(0, budgetCap - staged);
  const status = state.settlement_status ?? "UNFUNDED";
  const trustMet = winThreshold > 0 && state.compliance >= winThreshold;
  const escrowMet = status === "PAYMENT_VERIFIED" || status === "SETTLED";
  const canStage =
    (status === "TERMS_AGREED" || status === "SHORTFALL") &&
    shortfall > 0 &&
    shortfall <= remainingBudget &&
    state.call_status === "ACTIVE";

  const statusTone = escrowMet
    ? "border-crt/60 bg-crt/10 text-crt"
    : status === "ESCROW_STAGED"
      ? "border-gold/60 bg-gold/15 text-gold"
      : status === "TERMS_AGREED"
        ? "border-sky-400/50 bg-sky-400/10 text-sky-300"
        : status === "SHORTFALL" || state.budget_exceeded_flag
          ? "border-alert/60 bg-alert/10 text-alert"
          : "border-noir-600 bg-noir-950/70 text-noir-300";

  const statusLabel = (() => {
    switch (status) {
      case "ESCROW_STAGED":
        return `ESCROW STAGED${state.escrow_ref_short ? ` (${state.escrow_ref_short})` : ""}`;
      case "PAYMENT_VERIFIED":
        return "VERIFIED";
      case "SETTLED":
        return "SETTLED";
      case "TERMS_AGREED":
        return "TERMS AGREED";
      case "SHORTFALL":
        return `SHORTFALL ${fmtUsd(shortfall)}`;
      default:
        return "UNFUNDED";
    }
  })();

  return (
    <section
      aria-label="Deal desk and escrow ledger"
      className="border border-noir-600 bg-noir-900/80 px-4 py-3 font-mono"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-noir-800 pb-2">
        <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.18em] text-noir-300">
          <Lock className="h-3 w-3 text-crt" />
          Deal Desk
        </span>
        <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.12em]">
          <span
            className={`inline-flex items-center gap-1 border px-1.5 py-0.5 ${
              trustMet
                ? "border-crt/60 bg-crt/10 text-crt"
                : "border-noir-700 bg-noir-950/70 text-noir-400"
            }`}
          >
            {trustMet && <CheckCircle2 className="h-3 w-3" />}
            Trust
          </span>
          <span
            className={`inline-flex items-center gap-1 border px-1.5 py-0.5 ${
              escrowMet
                ? "border-crt/60 bg-crt/10 text-crt"
                : "border-noir-700 bg-noir-950/70 text-noir-400"
            }`}
          >
            {escrowMet && <ShieldCheck className="h-3 w-3" />}
            Escrow
          </span>
        </div>
      </div>

      <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11px] tabular-nums sm:grid-cols-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.12em] text-noir-500">
            Budget
          </div>
          <div className="text-noir-100">{fmtUsd(budgetCap)}</div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-[0.12em] text-noir-500">
            Ask
          </div>
          <div className="text-gold">{fmtUsd(ask)}</div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-[0.12em] text-noir-500">
            Rival
          </div>
          <div className="text-alert">{rivalBand}</div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-[0.12em] text-noir-500">
            Offer
          </div>
          <div
            className={
              state.budget_exceeded_flag
                ? "text-alert"
                : state.effective_floor_met
                  ? "text-crt"
                  : "text-noir-200"
            }
          >
            {fmtUsd(offer)}
            {state.budget_exceeded_flag ? " (!)" : ""}
          </div>
        </div>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-noir-800 pt-2.5 text-[10px] uppercase tracking-[0.12em]">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`border px-2 py-0.5 ${statusTone}`}>
            {statusLabel}
          </span>
          <span className="text-noir-400 tabular-nums">
            Left: {fmtUsd(remainingBudget)}
          </span>
          {(state.leverage_discount_pct ?? 0) > 0 && (
            <span className="text-crt tabular-nums">
              Lev -{Math.round((state.leverage_discount_pct ?? 0) * 100)}%
            </span>
          )}
        </div>

        {canStage && (
          <button
            type="button"
            disabled={staging}
            onClick={() => onStageEscrow(shortfall)}
            className="border border-crt/60 bg-crt/10 px-3 py-1 text-[10px] uppercase tracking-[0.14em] text-crt transition hover:bg-crt/20 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {staging ? "Staging..." : `Stage Escrow (${fmtUsd(shortfall)})`}
          </button>
        )}
      </div>

      {status === "ESCROW_STAGED" && stagedPin && (
        <div className="mt-2 border border-gold/50 bg-gold/10 px-2.5 py-1.5 text-[11px] tracking-[0.12em] text-gold">
          READ PIN <span className="font-semibold text-white">{stagedPin}</span>{" "}
          OR TAP{" "}
          <span className="font-semibold text-white">#{stagedPin}#</span>
        </div>
      )}

      {error && (
        <p className="mt-2 text-[11px] text-alert" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
