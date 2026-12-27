import { useEffect, useRef } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  Fingerprint,
  ShieldCheck,
  X,
} from "lucide-react";

import { formatDuration, titleCase } from "../../services/format";
import type {
  Difficulty,
  TacticMetadata,
  VerifyIntelResult,
} from "../../types/broker";

const DIFFICULTIES: readonly Difficulty[] = ["EASY", "MEDIUM", "HARD", "HELL"];
const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function isDifficulty(value: string): value is Difficulty {
  return (DIFFICULTIES as readonly string[]).includes(value);
}

const VULNERABILITY_LABEL: Record<string, string> = {
  suspicion: "Suspicion Spike",
  leverage_exposed: "Leverage Exposed",
  patience: "Patience Collapse",
  none: "No Clear Weakness",
};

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

interface DossierModalProps {
  result: VerifyIntelResult | null;
  tactics: Record<string, TacticMetadata>;
  relationshipDelta?: number | null;
  relationshipStageBefore?: string | null;
  relationshipStageAfter?: string | null;
  knownName?: string | null;
  nameRemembered?: boolean;
  onClose: () => void;
  onEscalate?: (tier: Difficulty) => void;
}

export function DossierModal({
  result,
  tactics,
  relationshipDelta,
  relationshipStageBefore,
  relationshipStageAfter,
  knownName,
  nameRemembered,
  onClose,
  onEscalate,
}: DossierModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!result) return;
    const previousFocus = document.activeElement as HTMLElement | null;
    closeButtonRef.current?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const focusable = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey) {
        if (
          document.activeElement === first ||
          !dialogRef.current.contains(document.activeElement)
        ) {
          event.preventDefault();
          last.focus();
        }
      } else if (
        document.activeElement === last ||
        !dialogRef.current.contains(document.activeElement)
      ) {
        event.preventDefault();
        first.focus();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
      previousFocus?.focus?.();
    };
  }, [result]);

  if (!result) return null;
  const { dossier, similarity } = result;
  const vulnerability =
    VULNERABILITY_LABEL[dossier.top_vulnerability] ??
    titleCase(dossier.top_vulnerability);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dossier-modal-title"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="pointer-events-none fixed inset-0 animate-green-flash" />

      <div
        ref={dialogRef}
        className="relative max-h-[92vh] w-full max-w-2xl animate-rise-in overflow-y-auto border border-crt/40 bg-noir-900 shadow-crt"
      >
        <div className="pointer-events-none absolute inset-0 opacity-[0.04] [background-image:repeating-linear-gradient(0deg,transparent,transparent_2px,#58ffa1_3px)]" />

        <div className="relative flex items-start justify-between gap-4 border-b border-crt/25 px-5 py-4 sm:px-7">
          <div>
            <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.24em] text-crt/90">
              <ShieldCheck className="h-3.5 w-3.5" />
              {dossier.verdict_code || "Psychological Dossier"}
            </div>
            <h2
              id="dossier-modal-title"
              className="mt-2 font-display text-3xl tracking-[0.1em] text-white sm:text-4xl"
            >
              {dossier.consequence_stamp ? (
                dossier.consequence_stamp
              ) : (
                <>
                  INTEL VERIFIED{" "}
                  <span className="text-crt">// DEAL CLOSED</span>
                </>
              )}
            </h2>
            <p className="mt-1 font-mono text-[11px] uppercase tracking-[0.16em] text-noir-400">
              {dossier.case_code ? `${dossier.case_code} — ` : ""}
              {dossier.difficulty} MODE — {formatDuration(dossier.duration_sec)}{" "}
              — {similarity.toFixed(1)}% MATCH
            </p>
            {(typeof relationshipDelta === "number" ||
              (nameRemembered && knownName)) && (
              <div className="mt-2 flex flex-wrap gap-2 font-mono text-[10px] uppercase tracking-[0.14em]">
                {typeof relationshipDelta === "number" && (
                  <span
                    className={`border px-2 py-0.5 ${
                      relationshipDelta >= 0
                        ? "border-crt/40 bg-crt/10 text-crt"
                        : "border-alert/40 bg-alert/10 text-alert"
                    }`}
                  >
                    Trust:{" "}
                    {STAGE_LABELS[relationshipStageBefore ?? "STRANGER"] ??
                      titleCase(relationshipStageBefore ?? "STRANGER")}{" "}
                    →{" "}
                    {STAGE_LABELS[
                      relationshipStageAfter ??
                        relationshipStageBefore ??
                        "STRANGER"
                    ] ??
                      titleCase(
                        relationshipStageAfter ??
                          relationshipStageBefore ??
                          "STRANGER",
                      )}{" "}
                    ({formatTrustDelta(relationshipDelta)})
                  </span>
                )}
                {nameRemembered && knownName && (
                  <span className="border border-gold/40 bg-gold/10 px-2 py-0.5 text-gold">
                    Name Logged: {knownName}
                  </span>
                )}
              </div>
            )}
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Close dossier"
            className="shrink-0 border border-noir-600 p-2 text-noir-400 transition hover:border-crt/50 hover:text-crt"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {dossier.epilogue && (
          <div className="relative border-b border-noir-700/80 px-5 py-4 sm:px-7">
            <div className="border-l-2 border-crt bg-noir-950/75 px-4 py-3">
              <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-crt/90">
                Case Outcome
              </div>
              <p className="mt-1.5 text-sm leading-relaxed text-noir-100">
                {dossier.epilogue}
              </p>
            </div>
          </div>
        )}

        <div className="relative grid gap-4 px-5 py-5 sm:grid-cols-3 sm:px-7">
          <div className="border border-noir-700 bg-noir-950/60 px-3 py-3">
            <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
              <Clock3 className="h-3 w-3" /> time taken
            </div>
            <div className="mt-1 font-display text-2xl tracking-wider tabular-nums text-white">
              {formatDuration(dossier.duration_sec)}
            </div>
          </div>
          <div className="border border-noir-700 bg-noir-950/60 px-3 py-3">
            <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
              <Fingerprint className="h-3 w-3" /> top vulnerability
            </div>
            <div className="mt-1 font-display text-xl tracking-wide text-gold">
              {vulnerability}
            </div>
          </div>
          <div className="border border-noir-700 bg-noir-950/60 px-3 py-3">
            <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
              <ArrowUpRight className="h-3 w-3" /> next tier
            </div>
            <div className="mt-1 font-display text-2xl tracking-wider text-crt">
              {dossier.next_tier}
            </div>
          </div>
        </div>

        {dossier.deal_grade && (
          <div className="relative px-5 pb-4 sm:px-7">
            <div className="flex flex-wrap items-center justify-between gap-2 border border-gold/40 bg-gold/10 px-3 py-2 font-mono text-[11px] uppercase tracking-[0.14em] text-gold">
              <span>
                Deal Grade:{" "}
                <strong className="text-white">{dossier.deal_grade}</strong>
              </span>
              {typeof dossier.deal_efficiency_pct === "number" && (
                <span className="tabular-nums text-crt">
                  {dossier.deal_efficiency_pct >= 0
                    ? `Saved ${dossier.deal_efficiency_pct.toFixed(1)}% of budget`
                    : `${Math.abs(dossier.deal_efficiency_pct).toFixed(1)}% over budget`}
                </span>
              )}
            </div>
          </div>
        )}

        <div className="relative px-5 pb-5 sm:px-7">
          <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-noir-500">
            Tactics survived
          </div>
          {dossier.tactics_survived.length === 0 ? (
            <p className="mt-2 text-sm text-noir-500">
              No tactics recorded. No pressure was needed.
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {dossier.tactics_survived.map((code) => {
                const info = tactics[code] ?? {
                  name: code.replace(/_/g, " "),
                  source: "Engine",
                  summary: "Tactical counter.",
                };
                return (
                  <li
                    key={code}
                    className="flex items-start gap-3 border border-noir-700 bg-noir-850/70 px-3 py-2"
                  >
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-crt" />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-display text-lg tracking-wide text-white">
                          {info.name}
                        </span>
                        <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
                          {info.source}
                        </span>
                      </div>
                      <p className="mt-0.5 text-sm leading-snug text-noir-400">
                        {info.summary}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="relative space-y-3 border-t border-noir-700 px-5 py-4 sm:px-7">
          {dossier.next_hook && (
            <p className="font-mono text-[11px] leading-relaxed text-gold">
              {dossier.next_hook}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
              outcome: {titleCase(dossier.call_status)}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              {onEscalate && isDifficulty(dossier.next_tier) && (
                <button
                  type="button"
                  onClick={() => onEscalate(dossier.next_tier as Difficulty)}
                  className="inline-flex items-center gap-2 border border-gold/70 bg-gold/15 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.18em] text-gold transition hover:bg-gold/25"
                >
                  <ArrowUpRight className="h-3.5 w-3.5" />
                  {dossier.next_tier === dossier.difficulty
                    ? `Replay ${dossier.difficulty}`
                    : `Escalate to ${dossier.next_tier}`}
                </button>
              )}
              <button
                type="button"
                onClick={onClose}
                className="inline-flex items-center gap-2 border border-crt/60 bg-crt/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.18em] text-crt transition hover:bg-crt/20"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Close Dossier
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
