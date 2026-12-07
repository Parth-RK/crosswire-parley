import { useEffect, useMemo, useState } from "react";

import { fetchChapters } from "../services/api";
import type { ChapterSummary, Difficulty } from "../types/broker";

const FALLBACK_CHAPTER: ChapterSummary = {
  chapter_id: "the_broker",
  title: "The Broker",
  subtitle: "Black-Market Information Fixer",
  tagline: "Break a deterministic voice-first NPC before the auction closes.",
  version: "1.0",
  npc_codename: "The Broker",
  default_difficulty: "MEDIUM",
  rival_label: "line two",
  artifact_label: "Decrypt Intel",
  artifact_match_threshold: 85,
  briefing_steps: [
    "Speak naturally. The Broker reads intent, tone, contradictions, and leverage off the hot path.",
    "Push compliance past the tier threshold without letting suspicion hit 100% or patience hit zero.",
    "On a win, type the exact intel sentence you heard into the decrypt terminal. Typos within 15% still pass.",
  ],
  difficulties: {
    EASY: {
      label: "Easy",
      tagline: "Warm table. Loose lips.",
      time_limit_sec: 180,
      win_threshold: 0.75,
      compliance: 0.35,
      suspicion: 0.15,
      patience: 0.9,
      accent: "Street-Smart Brooklyn / Casual Fixer",
    },
    MEDIUM: {
      label: "Medium",
      tagline: "Professional. Patient. Armed.",
      time_limit_sec: 240,
      win_threshold: 0.85,
      compliance: 0.2,
      suspicion: 0.3,
      patience: 0.8,
      accent: "Sharp Cockney / East London Syndicate",
    },
    HARD: {
      label: "Hard",
      tagline: "Reads people for sport.",
      time_limit_sec: 300,
      win_threshold: 0.9,
      compliance: 0.1,
      suspicion: 0.45,
      patience: 0.7,
      accent: "Cold Eastern European / Clinical Fixer",
    },
    HELL: {
      label: "Hell",
      tagline: "Browser SDK only. No mercy.",
      time_limit_sec: 420,
      win_threshold: 0.95,
      compliance: 0,
      suspicion: 0.55,
      patience: 0.6,
      accent: "Gravelly Southern / Unhinged Auctioneer-Fixer",
    },
  },
  tactics: {
    ACCUSATION_AUDIT: {
      name: "Accusation Audit",
      source: "Chris Voss",
      summary: "Names the fear before the caller can hide it.",
    },
    MIRRORING: {
      name: "Mirroring",
      source: "Chris Voss",
      summary: "Repeats the last few words to force elaboration.",
    },
    LABELING: {
      name: "Labeling",
      source: "Chris Voss",
      summary: "Puts a name on the caller's emotional state.",
    },
    CALIBRATED_QUESTION: {
      name: "Calibrated Question",
      source: "Chris Voss",
      summary: "Hands the problem back as a 'how' or 'what'.",
    },
    FRAME_CONTROL: {
      name: "Frame Control",
      source: "Oren Klaff",
      summary: "Refuses the caller's frame and resets the room.",
    },
    ARTIFICIAL_URGENCY: {
      name: "Artificial Urgency",
      source: "Robert Cialdini",
      summary: "Compresses the decision window to force action.",
    },
    EGO_BAITING: {
      name: "Ego Baiting",
      source: "Chris Voss",
      summary: "Dares the caller to prove their own status.",
    },
    GUILT_INDUCTION: {
      name: "Guilt Induction",
      source: "Robert Cialdini",
      summary: "Makes the caller feel they owe reciprocity.",
    },
    SCARCITY: {
      name: "Scarcity",
      source: "Robert Cialdini",
      summary: "Reminds the caller the asset disappears soon.",
    },
    AUTHORITY: {
      name: "Authority",
      source: "Robert Cialdini",
      summary: "Leans on credentials, results, and the pecking order.",
    },
    COMMITMENT_TRAP: {
      name: "Commitment Trap",
      source: "Robert Cialdini",
      summary: "Pins the caller to an earlier contradiction.",
    },
    FINAL_TEST: {
      name: "Final Test",
      source: "The Broker",
      summary: "One last proof before the intel is released.",
    },
    RELEASE_INTEL: {
      name: "Release Intel",
      source: "The Broker",
      summary: "Drops the act and delivers the payoff.",
    },
    TERMINATE_HANGUP: {
      name: "Terminate Hangup",
      source: "The Broker",
      summary: "Burns the line and ends the negotiation.",
    },
    TERMINATE_SOLD: {
      name: "Sold to Rival",
      source: "The Broker",
      summary: "Line two wins; the auction closes without you.",
    },
  },
};

export const DIFFICULTY_ORDER: Difficulty[] = ["EASY", "MEDIUM", "HARD", "HELL"];

export function useChapters() {
  const [chapters, setChapters] = useState<ChapterSummary[]>([FALLBACK_CHAPTER]);
  const [activeChapterId, setActiveChapterId] = useState<string>(
    FALLBACK_CHAPTER.chapter_id,
  );
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    fetchChapters()
      .then((res) => {
        if (!active || !res.chapters.length) return;
        setChapters(res.chapters);
        setActiveChapterId(res.default_chapter_id || res.chapters[0].chapter_id);
      })
      .catch(() => {
        // Fallback chapter keeps UI usable in offline/preview mode.
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const activeChapter = useMemo(
    () =>
      chapters.find((item) => item.chapter_id === activeChapterId) ??
      chapters[0] ??
      FALLBACK_CHAPTER,
    [chapters, activeChapterId],
  );

  return {
    chapters,
    activeChapter,
    activeChapterId: activeChapter.chapter_id,
    setActiveChapterId,
    loaded,
  };
}
