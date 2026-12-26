import type { LucideIcon } from "lucide-react";
import { Shield, Skull, Sparkles, Target } from "lucide-react";

import { DIFFICULTY_ORDER } from "../../hooks/useChapters";
import { formatDuration, percent } from "../../services/format";
import type { Difficulty, DifficultyMetadata } from "../../types/broker";

const ICONS: Record<Difficulty, LucideIcon> = {
  EASY: Sparkles,
  MEDIUM: Target,
  HARD: Shield,
  HELL: Skull,
};

const STYLES: Record<
  Difficulty,
  { text: string; border: string; bg: string; glow: string; dot: string }
> = {
  EASY: {
    text: "text-emerald-300",
    border: "border-emerald-400/60",
    bg: "bg-emerald-400/10",
    glow: "shadow-[0_0_18px_rgba(52,211,153,0.22)]",
    dot: "bg-emerald-400",
  },
  MEDIUM: {
    text: "text-gold",
    border: "border-gold/60",
    bg: "bg-gold/10",
    glow: "shadow-[0_0_18px_rgba(232,196,106,0.22)]",
    dot: "bg-gold",
  },
  HARD: {
    text: "text-orange-300",
    border: "border-orange-400/60",
    bg: "bg-orange-400/10",
    glow: "shadow-[0_0_18px_rgba(251,146,60,0.22)]",
    dot: "bg-orange-400",
  },
  HELL: {
    text: "text-alert",
    border: "border-alert/60",
    bg: "bg-alert/10",
    glow: "shadow-alert",
    dot: "bg-alert",
  },
};

interface DifficultySelectorProps {
  value: Difficulty;
  difficulties: Record<Difficulty, DifficultyMetadata>;
  onChange: (difficulty: Difficulty) => void;
  disabled?: boolean;
}

export function DifficultySelector({
  value,
  difficulties,
  onChange,
  disabled = false,
}: DifficultySelectorProps) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {DIFFICULTY_ORDER.map((id) => {
        const meta = difficulties[id];
        const Icon = ICONS[id];
        const style = STYLES[id];
        const selected = id === value;
        return (
          <button
            key={id}
            type="button"
            aria-pressed={selected}
            disabled={disabled}
            onClick={() => onChange(id)}
            className={[
              "group relative overflow-hidden border px-3 py-3 text-left transition",
              "disabled:cursor-not-allowed disabled:opacity-60",
              selected
                ? `${style.border} ${style.bg} ${style.glow}`
                : "border-noir-600 bg-noir-850/80 hover:border-noir-500 hover:bg-noir-800",
            ].join(" ")}
          >
            <div className="flex items-center justify-between">
              <Icon
                className={[
                  "h-4 w-4",
                  selected
                    ? style.text
                    : "text-noir-500 group-hover:text-noir-400",
                ].join(" ")}
              />
              <span
                className={[
                  "font-mono text-[10px] uppercase tracking-[0.22em]",
                  selected ? style.text : "text-noir-500",
                ].join(" ")}
              >
                {formatDuration(meta.time_limit_sec)}
              </span>
            </div>
            <div
              className={[
                "mt-3 font-display text-2xl leading-none tracking-[0.12em]",
                selected ? "text-white" : "text-noir-400",
              ].join(" ")}
            >
              {meta.label}
            </div>
            <div className="mt-1 truncate font-mono text-[10px] text-noir-500">
              {meta.tagline}
            </div>
            <div className="mt-2.5 grid grid-cols-2 gap-x-2 gap-y-0.5 border-t border-noir-700/80 pt-2 font-mono text-[10px] tabular-nums text-noir-400">
              <span>
                CMP <span className="text-crt">{percent(meta.compliance)}%</span>
              </span>
              <span>
                WIN <span className="text-crt">{percent(meta.win_threshold)}%</span>
              </span>
              <span>
                SUS <span className="text-orange-300">{percent(meta.suspicion)}%</span>
              </span>
              <span>
                PAT <span className="text-gold">{percent(meta.patience)}%</span>
              </span>
            </div>
            {selected && (
              <span
                className={`absolute inset-x-0 bottom-0 h-0.5 ${style.dot}`}
              />
            )}
          </button>
        );
      })}
    </div>
  );
}
