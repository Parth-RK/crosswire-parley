import { FormEvent, useEffect, useRef, useState } from "react";
import {
  ChevronRight,
  Loader2,
  Lock,
  ShieldCheck,
  ShieldX,
  Terminal,
} from "lucide-react";

import { verifyIntelArtifact } from "../../services/api";
import type { VerifyIntelResult } from "../../types/broker";

interface DecryptTerminalProps {
  callerId: string;
  chapterId: string;
  artifactLabel: string;
  matchThreshold: number;
  npcCodename: string;
  unlocked: boolean;
  alreadyVerified?: boolean;
  verdictCode?: string;
  onReopenDossier?: () => void;
  onVerified: (result: VerifyIntelResult) => void;
}

export function DecryptTerminal({
  callerId,
  chapterId,
  artifactLabel,
  matchThreshold,
  npcCodename,
  unlocked,
  alreadyVerified = false,
  verdictCode,
  onReopenDossier,
  onVerified,
}: DecryptTerminalProps) {
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [similarity, setSimilarity] = useState<number | null>(null);
  const [verified, setVerified] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitted = text.trim();
    if (!submitted || pending || !unlocked) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setPending(true);
    setError(null);
    setSimilarity(null);
    setVerified(false);

    try {
      const result = await verifyIntelArtifact({
        callerId,
        submittedText: submitted,
        chapterId,
        signal: controller.signal,
      });
      if (controller.signal.aborted || abortRef.current !== controller) return;
      setSimilarity(result.similarity);
      setVerified(result.verified);
      if (result.verified && result.dossier) {
        onVerified({
          dossier: result.dossier,
          similarity: result.similarity,
        });
      }
    } catch (caught) {
      if (controller.signal.aborted || abortRef.current !== controller) return;
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      if (abortRef.current === controller) {
        setPending(false);
      }
    }
  }

  return (
    <section className="relative overflow-hidden border border-crt/25 bg-noir-950 shadow-crt">
      <div className="pointer-events-none absolute inset-0 opacity-[0.06] [background-image:repeating-linear-gradient(0deg,transparent,transparent_2px,#58ffa1_3px)]" />
      <header className="relative flex items-center justify-between border-b border-crt/20 px-4 py-3">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-crt" />
          <h2 className="font-mono text-[11px] uppercase tracking-[0.28em] text-crt">
            {artifactLabel}
          </h2>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-crt/60">
          fuzzy match &gt;= {matchThreshold}%
        </span>
      </header>

      <div className="relative px-4 py-4">
        {!unlocked ? (
          <div className="flex items-start gap-3 border border-noir-700 bg-noir-900/70 px-3 py-3">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-noir-500" />
            <div>
              <p className="font-mono text-xs uppercase tracking-[0.18em] text-noir-400">
                Terminal locked
              </p>
              <p className="mt-1 text-sm leading-relaxed text-noir-500">
                Break {npcCodename}&apos;s compliance threshold. The intel
                sentence is released only on a win, then you can type what you
                heard.
              </p>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3">
            <label
              htmlFor="intel"
              className="block font-mono text-[10px] uppercase tracking-[0.2em] text-crt/70"
            >
              Type the sentence exactly as you heard it. Typos are forgiven.
            </label>
            {alreadyVerified && (
              <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-crt/80">
                Session previously verified — re-enter to reopen the dossier.
              </p>
            )}
            <div className="flex items-center gap-2 border border-crt/30 bg-black/50 px-3 py-2 focus-within:border-crt/70">
              <ChevronRight className="h-4 w-4 shrink-0 text-crt" />
              <input
                id="intel"
                name="intel"
                value={text}
                onChange={(event) => setText(event.target.value)}
                maxLength={2000}
                autoComplete="off"
                spellCheck={false}
                placeholder="type the exact sentence you heard..."
                className="min-w-0 flex-1 bg-transparent font-mono text-sm text-crt placeholder:text-crt/60 focus:outline-none"
              />
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-[10px] text-noir-500">
                {text.trim().length}/2000
              </span>
              <button
                type="submit"
                disabled={!text.trim() || pending}
                className="inline-flex items-center gap-2 border border-crt/60 bg-crt/10 px-4 py-2 font-mono text-[11px] uppercase tracking-[0.2em] text-crt transition hover:bg-crt/20 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {pending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <ShieldCheck className="h-3.5 w-3.5" />
                )}
                {pending ? "checking" : "decrypt"}
              </button>
            </div>
          </form>
        )}

        {similarity !== null && (
          <div
            className={[
              "mt-3 flex flex-wrap items-center justify-between gap-2 border px-3 py-2 font-mono text-xs",
              verified
                ? "border-crt/50 bg-crt/10 text-crt"
                : "border-alert/50 bg-alert/10 text-alert",
            ].join(" ")}
          >
            <div className="flex items-start gap-2">
              {verified ? (
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <ShieldX className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <div>
                <span>
                  {verified ? "INTEL VERIFIED // DEAL CLOSED" : "INTEL REJECTED"} —{" "}
                  {similarity.toFixed(1)}% similarity
                  {!verified && ` (${matchThreshold}% required)`}
                </span>
                {verified && verdictCode && (
                  <div className="mt-0.5 text-[10px] uppercase tracking-[0.14em] text-crt/90">
                    → {verdictCode}
                  </div>
                )}
              </div>
            </div>
            {verified && onReopenDossier && (
              <button
                type="button"
                onClick={onReopenDossier}
                className="border border-crt/50 bg-crt/10 px-2.5 py-1 text-[10px] uppercase tracking-[0.14em] text-crt transition hover:bg-crt/20"
              >
                Open Dossier
              </button>
            )}
          </div>
        )}

        {error && (
          <div className="mt-3 border border-alert/50 bg-alert/10 px-3 py-2 font-mono text-xs text-alert">
            {error}
          </div>
        )}
      </div>
    </section>
  );
}
