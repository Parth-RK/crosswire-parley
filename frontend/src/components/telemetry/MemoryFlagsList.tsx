import { FileWarning } from "lucide-react";

interface MemoryFlagsListProps {
  flags: string[];
  liesDetected: number;
  contradictionDetail?: string | null;
}

export function MemoryFlagsList({
  flags,
  liesDetected,
  contradictionDetail,
}: MemoryFlagsListProps) {
  return (
    <div className="border-t border-noir-700 px-4 py-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileWarning className="h-3.5 w-3.5 text-noir-500" />
          <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-noir-500">
            Memory flags
          </span>
        </div>
        {liesDetected > 0 && (
          <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-alert">
            contradiction logged
          </span>
        )}
      </div>
      {contradictionDetail && (
        <p className="mt-2 border border-alert/40 bg-alert/10 px-2 py-1 font-mono text-[10px] text-alert">
          Contradiction: {contradictionDetail}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-1.5">
        {flags.length === 0 ? (
          <span className="font-mono text-[11px] text-noir-600">
            no leverage logged yet
          </span>
        ) : (
          flags.slice(-8).map((flag) => (
            <span
              key={flag}
              className="border border-noir-600 bg-noir-800 px-2 py-0.5 font-mono text-[10px] text-noir-300"
            >
              {flag}
            </span>
          ))
        )}
      </div>
    </div>
  );
}
