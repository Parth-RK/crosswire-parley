import { AlertTriangle } from "lucide-react";

import type { TacticMetadata } from "../../types/broker";

interface TacticBadgeProps {
  activeTactic: string | undefined;
  tactics: Record<string, TacticMetadata>;
  liesDetected: number;
}

export function TacticBadge({
  activeTactic,
  tactics,
  liesDetected,
}: TacticBadgeProps) {
  const info: TacticMetadata =
    (activeTactic && tactics[activeTactic]) || {
      name: activeTactic ? activeTactic.replace(/_/g, " ") : "No Pressure",
      source: activeTactic ? "Engine" : "System",
      summary: activeTactic ? "Active tactical counter." : "Awaiting the caller.",
    };

  return (
    <div className="border-t border-noir-700 bg-noir-950/60 px-4 py-4">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-noir-500">
          Active Tactic
        </span>
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-alert">
          {liesDetected} lies caught
        </span>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 shrink-0 text-gold" />
        <span className="font-display text-xl tracking-[0.1em] text-white">
          {info.name}
        </span>
      </div>
      <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.16em] text-noir-500">
        {info.source}
      </p>
      <p className="mt-2 text-sm leading-relaxed text-noir-300">
        {info.summary}
      </p>
    </div>
  );
}
