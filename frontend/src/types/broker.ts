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
  timestamp: number;
}

export type CallPhase =
  | "standby"
  | "connecting"
  | "live"
  | "evaluating"
  | "idle-warning"
  | "ended";

export interface StateDelta {
  compliance: number;
  suspicion: number;
  patience: number;
  leverage_exposed: number;
}

export interface MemoryEntryView {
  kind: "fact" | "term" | "tell" | "unclear";
  key: string;
  value: string;
  supersedes?: string | null;
}

export type RelationshipStage =
  | "BURNED"
  | "SUSPECT"
  | "STRANGER"
  | "FAMILIAR"
  | "TRUSTED"
  | "INNER_CIRCLE";

export interface CallerMemoryResponse {
  caller_id: string;
  chapter_id: string;
  story_id: string | null;
  is_custom_story: boolean;
  known_name: string | null;
  alias_count: number;
  relationship_stage: RelationshipStage;
  relationship_label: string;
  relationship_score: number;
  total_calls: number;
  total_attempts: number;
  wins: number;
  last_outcome: string;
  last_call_ended_at: string | null;
  last_verdict_code: string | null;
  has_unverified_last_lead: boolean;
  can_reset: boolean;
}

export interface RotateIdentityResponse {
  new_caller_id: string;
  finops_preserved: boolean;
}

export type SettlementStatus =
  | "UNFUNDED"
  | "TERMS_AGREED"
  | "SHORTFALL"
  | "ESCROW_STAGED"
  | "PAYMENT_VERIFIED"
  | "SETTLED";

export interface StageEscrowResponse {
  settlement_status: SettlementStatus;
  escrow_staged_usd: number;
  remaining_budget_usd: number;
  escrow_ref_short: string | null;
  escrow_pin: string | null;
}

export interface BrokerState {
  event: BrokerEventName;
  chapter_id: string;
  call_sid: string;
  turn_count: number;
  eval_seq?: number;
  time_limit_sec: number;
  time_remaining_sec: number;
  compliance: number;
  suspicion: number;
  patience: number;
  leverage_exposed: number;
  active_tactic: TacticID | string;
  caller_lies_detected: number;
  soft_tells?: number;
  memory_flags: string[];
  memory_entries?: MemoryEntryView[];
  intel_released: boolean;
  call_status: CallStatus;
  last_intent: string | null;
  last_move?: string | null;
  last_tone: string | null;
  conflict_kind?: string;
  reason_tags?: string[];
  caller_archetype?: string;
  last_delta: StateDelta | null;
  contradiction_detail: string | null;
  evaluation_failed: boolean;
  loss_fallout?: string | null;
  relationship_stage?: RelationshipStage | string;
  known_name?: string | null;
  relationship_delta?: number | null;
  relationship_stage_after?: RelationshipStage | string | null;
  name_remembered_this_call?: boolean;
  caller_budget_cap_usd?: number;
  broker_current_ask_usd?: number;
  rival_bid_band?: string;
  quoted_offer_usd?: number;
  committed_offer_usd?: number;
  escrow_staged_usd?: number;
  required_earnest_pct?: number;
  required_earnest_usd?: number;
  leverage_discount_pct?: number;
  settlement_status?: SettlementStatus;
  escrow_ref_short?: string | null;
  effective_floor_met?: boolean;
  budget_exceeded_flag?: boolean;
  deal_efficiency_pct?: number | null;
  deal_grade?: "S" | "A" | "B" | "C" | null;
}

type TacticID = string;

export type SocketStatus =
  | "standby"
  | "connecting"
  | "live"
  | "retrying"
  | "auth-error";

export interface StoryAngle {
  label: string;
  hint: string;
}

export interface StoryBrief {
  case_code: string;
  hook: string;
  player_role: string;
  situation: string;
  objective: string;
  rival_threat: string;
  cover_angles: StoryAngle[];
}

export interface TierOverlayView {
  tier_label: string;
  tier_stakes: string;
}

export interface StoryPackSummary {
  story_id: string;
  source: "preset" | "custom";
  title: string;
  brief: StoryBrief;
  tier_overlays: Partial<Record<Difficulty, TierOverlayView>>;
  expires_at?: string;
}

export interface DifficultyMetadata {
  label: string;
  tagline: string;
  tier_label?: string;
  tier_stakes?: string;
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
  allows_custom_story?: boolean;
  default_story_id?: string;
  custom_story_examples?: string[];
  stories?: StoryPackSummary[];
  story?: StoryBrief | null;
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
  case_code?: string;
  verdict_code?: string;
  consequence_stamp?: string;
  epilogue?: string;
  next_hook?: string;
  settled_price_usd?: number | null;
  deal_efficiency_pct?: number | null;
  deal_grade?: "S" | "A" | "B" | "C" | null;
}

export interface VerifyIntelResponse {
  verified: boolean;
  similarity: number;
  dossier: Dossier | null;
}

export interface SessionStatusResponse {
  caller_id: string;
  chapter_id: string | null;
  story_id?: string | null;
  has_released_session: boolean;
  call_sid?: string;
  difficulty?: Difficulty;
  call_status?: CallStatus;
  duration_sec?: number;
  intel_released: boolean;
  intel_verified: boolean;
}

export interface HealthResponse {
  status: string;
  kill_switch: boolean;
  active_calls: number;
  chapters: string[];
  enforce_signatures: boolean;
  usage_alert_usd: number;
  usage_kill_switch_usd: number;
  twilio_configured: boolean;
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
