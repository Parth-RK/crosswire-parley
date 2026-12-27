import { useEffect, useId, useRef, useState } from "react";
import { RefreshCcw, UserCheck, X } from "lucide-react";

import type { CallerMemoryResponse, RelationshipStage } from "../../types/broker";

interface IdentityMemoryPanelProps {
  callerId: string;
  npcCodename: string;
  memory: CallerMemoryResponse | null;
  isCustomStory: boolean;
  busy: boolean;
  onRotate: () => Promise<string | null>;
}

const STAGE_BAR_CLASS: Record<RelationshipStage, string> = {
  BURNED: "bg-alert",
  SUSPECT: "bg-gold",
  STRANGER: "bg-noir-400",
  FAMILIAR: "bg-crt/80",
  TRUSTED: "bg-crt",
  INNER_CIRCLE: "bg-crt",
};

const STAGE_TEXT_CLASS: Record<RelationshipStage, string> = {
  BURNED: "text-alert",
  SUSPECT: "text-gold",
  STRANGER: "text-noir-300",
  FAMILIAR: "text-crt",
  TRUSTED: "text-crt",
  INNER_CIRCLE: "text-crt",
};

function shortId(value: string): string {
  if (value.length <= 18) return value;
  return `${value.slice(0, 12)}…${value.slice(-4)}`;
}

export function IdentityMemoryPanel({
  callerId,
  npcCodename,
  memory,
  isCustomStory,
  busy,
  onRotate,
}: IdentityMemoryPanelProps) {
  const hintId = useId();
  const [confirming, setConfirming] = useState(false);
  const [scrubPhase, setScrubPhase] = useState<"idle" | "wiping" | "rotated">("idle");
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const confirmTimerRef = useRef<number | null>(null);
  const scrubTimerRef = useRef<number | null>(null);
  const settleTimerRef = useRef<number | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (confirmTimerRef.current) window.clearTimeout(confirmTimerRef.current);
      if (scrubTimerRef.current) window.clearTimeout(scrubTimerRef.current);
      if (settleTimerRef.current) window.clearTimeout(settleTimerRef.current);
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  useEffect(() => {
    setConfirming(false);
  }, [callerId, memory?.has_unverified_last_lead]);

  const stage: RelationshipStage = memory?.relationship_stage ?? "STRANGER";
  const label = memory?.relationship_label ?? "Unknown Caller";
  const scorePct = Math.round((memory?.relationship_score ?? 0.2) * 100);
  const totalCalls = memory?.total_calls ?? 0;
  const wins = memory?.wins ?? 0;
  const knownName = memory?.known_name;
  const hasUnverified = Boolean(memory?.has_unverified_last_lead) && !isCustomStory;

  const summary = knownName
    ? `${knownName.toUpperCase()} · ${label.toUpperCase()} · ${totalCalls} ${totalCalls === 1 ? "CALL" : "CALLS"} · ${wins} ${wins === 1 ? "WIN" : "WINS"}`
    : `${label.toUpperCase()} · ${totalCalls === 0 ? "NO PRIOR RECORD" : `${totalCalls} ${totalCalls === 1 ? "CALL" : "CALLS"}`}`;

  async function executeRotate() {
    if (busy || scrubPhase === "wiping") return;
    setConfirming(false);
    setError(null);
    setScrubPhase("wiping");

    try {
      const nextId = await onRotate();
      scrubTimerRef.current = window.setTimeout(() => {
        setScrubPhase("rotated");
        const issued = nextId ? shortId(nextId) : shortId(callerId);
        setToast(
          `New burner identity issued (${issued}). ${npcCodename} will treat you as a stranger. Previous identity's memory stays archived in SQLite.`,
        );
        if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
        toastTimerRef.current = window.setTimeout(() => setToast(null), 6000);
        settleTimerRef.current = window.setTimeout(() => setScrubPhase("idle"), 500);
      }, 380);
    } catch (caught) {
      setScrubPhase("idle");
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }

  function handleClick() {
    if (busy || scrubPhase === "wiping") return;
    if (hasUnverified && !confirming) {
      setConfirming(true);
      if (confirmTimerRef.current) window.clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = window.setTimeout(() => setConfirming(false), 4000);
      return;
    }
    void executeRotate();
  }

  const borderClass =
    scrubPhase === "wiping"
      ? "border-gold/70"
      : scrubPhase === "rotated"
        ? "border-crt/60"
        : "border-noir-800";

  return (
    <div className="mt-3 space-y-2 border-t border-noir-800 pt-3">
      <div
        className={`relative overflow-hidden border bg-noir-950/60 px-3 py-2 transition-colors ${borderClass}`}
      >
        {scrubPhase === "wiping" && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 animate-scrub-flash bg-gradient-to-r from-transparent via-gold/25 to-transparent"
          />
        )}

        <div className="relative flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.12em]">
              <UserCheck
                className={`h-3 w-3 shrink-0 ${STAGE_TEXT_CLASS[stage]}`}
              />
              <span className="text-noir-500">File on you:</span>
              {scrubPhase === "wiping" ? (
                <span className="text-gold">Wiping caller record…</span>
              ) : scrubPhase === "rotated" ? (
                <span className="text-crt">Burner ID rotated</span>
              ) : (
                <span className={STAGE_TEXT_CLASS[stage]}>{summary}</span>
              )}
            </div>

            <div className="mt-1.5 h-0.5 w-full bg-noir-800">
              <div
                className={`h-full transition-all duration-300 ${STAGE_BAR_CLASS[stage]}`}
                style={{ width: `${Math.max(4, Math.min(100, scorePct))}%` }}
              />
            </div>

            {isCustomStory ? (
              <p className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-noir-400">
                Continuity: {knownName ? knownName.toUpperCase() : "UNKNOWN CALLER"}{" "}
                (read-only on custom case)
              </p>
            ) : hasUnverified ? (
              <p className="mt-1.5 font-mono text-[10px] leading-snug text-gold">
                Pending decrypt from last call — dialing now starts a new file and locks it.
              </p>
            ) : memory?.last_verdict_code ? (
              <p className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-noir-400">
                Last verified: {memory.last_verdict_code}
              </p>
            ) : null}
          </div>

          <button
            type="button"
            onClick={handleClick}
            disabled={busy || scrubPhase === "wiping"}
            aria-describedby={hintId}
            title="Keep to build trust, be remembered by name, and trigger follow-ups. Rotate for a fresh slate — today's call-time limit still applies."
            className={[
              "inline-flex shrink-0 items-center gap-1.5 border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.14em] transition disabled:cursor-not-allowed disabled:opacity-40",
              confirming
                ? "border-alert/70 bg-alert/15 text-alert hover:bg-alert/25"
                : "border-noir-700 bg-noir-900 text-noir-400 hover:border-crt/50 hover:text-crt",
            ].join(" ")}
          >
            <RefreshCcw
              className={`h-3 w-3 ${scrubPhase === "wiping" ? "animate-spin text-gold" : ""}`}
            />
            {confirming ? "Confirm Burner?" : "New Identity"}
          </button>
        </div>
      </div>

      <p
        id={hintId}
        className="font-mono text-[10px] leading-snug text-noir-500"
      >
        Keep to build trust, be remembered by name, and trigger follow-ups. Rotate for a fresh slate — today&apos;s call-time limit still applies.
      </p>

      {error && (
        <p className="font-mono text-[10px] text-alert" role="alert">
          {error}
        </p>
      )}

      {toast && (
        <div
          role="status"
          className="flex items-start justify-between gap-2 border border-crt/40 bg-crt/10 px-3 py-2 font-mono text-[10px] leading-relaxed text-crt"
        >
          <span>{toast}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            aria-label="Dismiss identity notice"
            className="shrink-0 text-crt/80 hover:text-crt"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
