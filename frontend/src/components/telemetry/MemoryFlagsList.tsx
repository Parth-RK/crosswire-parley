import { FileWarning } from "lucide-react";

import { titleCase } from "../../services/format";
import type { MemoryEntryView } from "../../types/broker";

interface MemoryFlagsListProps {
  flags: string[];
  entries?: MemoryEntryView[];
  liesDetected: number;
  contradictionDetail?: string | null;
}

function EntryGroup({
  label,
  items,
  toneClass,
}: {
  label: string;
  items: MemoryEntryView[];
  toneClass: string;
}) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-noir-500">
        {label}:
      </span>
      {items.slice(-6).map((item) => (
        <span
          key={`${item.kind}:${item.key}:${item.value}`}
          className={`border px-2 py-0.5 font-mono text-[10px] ${toneClass}`}
        >
          {titleCase(item.key)}: {item.value}
          {item.supersedes ? ` (was ${item.supersedes})` : ""}
        </span>
      ))}
    </div>
  );
}

export function MemoryFlagsList({
  flags,
  entries,
  liesDetected,
  contradictionDetail,
}: MemoryFlagsListProps) {
  const visibleEntries = (entries ?? []).filter((e) => e.kind !== "unclear");
  const facts = visibleEntries.filter((e) => e.kind === "fact");
  const terms = visibleEntries.filter((e) => e.kind === "term");
  const tells = visibleEntries.filter((e) => e.kind === "tell");

  return (
    <div className="border-t border-noir-700 px-4 py-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileWarning className="h-3.5 w-3.5 text-noir-500" />
          <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-noir-500">
            Memory ledger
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
      <div className="mt-2 space-y-1.5">
        {visibleEntries.length > 0 ? (
          <>
            <EntryGroup
              label="Claims"
              items={facts}
              toneClass="border-noir-600 bg-noir-800 text-noir-200"
            />
            <EntryGroup
              label="Terms"
              items={terms}
              toneClass="border-crt/35 bg-crt/10 text-crt"
            />
            <EntryGroup
              label="Tells"
              items={tells}
              toneClass="border-gold/40 bg-gold/10 text-gold"
            />
          </>
        ) : flags.length === 0 ? (
          <span className="font-mono text-[11px] text-noir-600">
            no claims or deal terms logged yet
          </span>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {flags.slice(-8).map((flag) => (
              <span
                key={flag}
                className="border border-noir-600 bg-noir-800 px-2 py-0.5 font-mono text-[10px] text-noir-300"
              >
                {flag}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
