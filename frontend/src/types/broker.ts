export type Difficulty = "EASY" | "MEDIUM" | "HARD" | "HELL";

export type CallStatus =
  | "ACTIVE"
  | "WON"
  | "LOST_SUSPICION"
  | "LOST_PATIENCE"
  | "LOST_SOLD_TO_RIVAL";

export type BrokerEventName = "STATE_UPDATE" | "SESSION_ENDED";

export type TranscriptRole = "caller" | "npc" | "system";

export interface TranscriptEntry {
  id: string;
  role: TranscriptRole;
  text: string;
  tactic: string;
}

export interface BrokerState {
  event: BrokerEventName;
  chapter_id: string;
  call_sid: string;
  turn_count: number;
  time_remaining_sec: number;
  compliance: number;
  suspicion: number;
  patience: number;
  leverage_exposed: number;
  active_tactic: string;
  caller_lies_detected: number;
  memory_flags: string[];
  intel_released: boolean;
  call_status: CallStatus;
}

export interface DifficultyMetadata {
  label: string;
  tagline: string;
  time_limit_sec: number;
  win_threshold: number;
  compliance: number;
  suspicion: number;
  patience: number;
  accent: string;
}

export interface TacticMetadata {
  name: string;
  source: string;
  summary: string;
}

export interface ChapterSummary {
  chapter_id: string;
  title: string;
  subtitle: string;
  tagline: string;
  version: string;
  npc_codename: string;
  default_difficulty: Difficulty;
  rival_label: string;
  artifact_label: string;
  artifact_match_threshold: number;
  briefing_steps: string[];
  difficulties: Record<Difficulty, DifficultyMetadata>;
  tactics: Record<string, TacticMetadata>;
}

export interface ChaptersResponse {
  default_chapter_id: string;
  chapters: ChapterSummary[];
}

export interface Dossier {
  chapter_id: string;
  difficulty: string;
  duration_sec: number;
  tactics_survived: string[];
  top_vulnerability: string;
  next_tier: string;
  call_status: string;
}

export interface VerifyIntelResponse {
  verified: boolean;
  similarity: number;
  dossier: Dossier;
}

export interface VerifyIntelResult {
  dossier: Dossier;
  similarity: number;
}

export type VoiceStatus =
  | "idle"
  | "requesting-token"
  | "registering"
  | "dialing"
  | "live"
  | "ended"
  | "error";
