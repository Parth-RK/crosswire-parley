"""Core psychological state vector, typed memory, enums, and UI event models."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.models.evaluation import CallerArchetype, ConflictKind, MemoryKind


class Difficulty(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    HELL = "HELL"


class CallStatus(str, Enum):
    ACTIVE = "ACTIVE"
    WON = "WON"
    LOST_SUSPICION = "LOST_SUSPICION"
    LOST_PATIENCE = "LOST_PATIENCE"
    LOST_SOLD_TO_RIVAL = "LOST_SOLD_TO_RIVAL"


class TacticID(str, Enum):
    ACCUSATION_AUDIT = "ACCUSATION_AUDIT"
    MIRRORING = "MIRRORING"
    LABELING = "LABELING"
    CALIBRATED_QUESTION = "CALIBRATED_QUESTION"
    FRAME_CONTROL = "FRAME_CONTROL"
    ARTIFICIAL_URGENCY = "ARTIFICIAL_URGENCY"
    EGO_BAITING = "EGO_BAITING"
    GUILT_INDUCTION = "GUILT_INDUCTION"
    SCARCITY = "SCARCITY"
    AUTHORITY = "AUTHORITY"
    COMMITMENT_TRAP = "COMMITMENT_TRAP"
    FINAL_TEST = "FINAL_TEST"
    RELEASE_INTEL = "RELEASE_INTEL"
    TERMINATE_HANGUP = "TERMINATE_HANGUP"
    TERMINATE_SOLD = "TERMINATE_SOLD"


TERMINAL_TACTICS = frozenset(
    {TacticID.RELEASE_INTEL, TacticID.TERMINATE_HANGUP, TacticID.TERMINATE_SOLD}
)


class ClientType(str, Enum):
    BROWSER_SDK = "browser_sdk"
    US_PSTN = "us_pstn"


class MemoryEntry(BaseModel):
    """Typed slot in the NPC's per-call working memory."""

    model_config = ConfigDict(extra="ignore")

    kind: MemoryKind
    key: str = Field(min_length=1, max_length=48)
    value: str = Field(min_length=1, max_length=80)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    turn_recorded: int = Field(default=0, ge=0)
    supersedes: str | None = None


class CallerProfile(BaseModel):
    """Rolling EMA behavioral profile updated deterministically each turn."""

    ema_evasion: float = Field(default=0.0, ge=0.0, le=1.0)
    ema_credibility: float = Field(default=0.5, ge=0.0, le=1.0)
    ema_hesitation: float = Field(default=0.0, ge=0.0, le=1.0)
    ema_desperation: float = Field(default=0.0, ge=0.0, le=1.0)
    ema_rapport: float = Field(default=0.5, ge=0.0, le=1.0)
    hard_lies: int = Field(default=0, ge=0)
    soft_tells: int = Field(default=0, ge=0)
    hostile_count: int = Field(default=0, ge=0)
    status_flex_count: int = Field(default=0, ge=0)
    archetype: CallerArchetype = CallerArchetype.UNKNOWN


SettlementStatus = Literal[
    "UNFUNDED",
    "TERMS_AGREED",
    "SHORTFALL",
    "ESCROW_STAGED",
    "PAYMENT_VERIFIED",
    "SETTLED",
]


class RelationshipStage(str, Enum):
    BURNED = "BURNED"
    SUSPECT = "SUSPECT"
    STRANGER = "STRANGER"
    FAMILIAR = "FAMILIAR"
    TRUSTED = "TRUSTED"
    INNER_CIRCLE = "INNER_CIRCLE"


class ReturningCallerContext(BaseModel):
    """Per-(caller_id, chapter/story) durable memory hydrated at call start."""

    caller_id: str
    chapter_id: str
    last_outcome: str = "NONE"
    last_difficulty: Difficulty = Difficulty.MEDIUM
    claimed_aliases: list[str] = Field(default_factory=list)
    exposed_weaknesses: list[str] = Field(default_factory=list)
    total_attempts: int = 0
    known_name: str | None = None
    relationship_score: float = Field(default=0.20, ge=0.0, le=1.0)
    relationship_stage: RelationshipStage = RelationshipStage.STRANGER
    total_calls: int = 0
    wins: int = 0
    consecutive_suspicion_losses: int = 0
    last_call_sid: str | None = None
    last_story_id: str | None = None
    last_lead_id: str | None = None
    last_verdict_code: str | None = None
    last_intel_released: bool = False
    last_intel_verified: bool = False
    last_call_ended_at: str | None = None
    seconds_since_last_call: int | None = None


class StateDelta(BaseModel):
    """Telemetry-friendly record of one turn's deterministic mutations."""

    compliance: float
    suspicion: float
    patience: float
    leverage_exposed: float


class UIEvent(BaseModel):
    """Compact state bus frame for ``/ws/ui/{caller_id}``."""

    event: Literal["STATE_UPDATE", "SESSION_ENDED"] = "STATE_UPDATE"
    chapter_id: str
    call_sid: str
    turn_count: int
    eval_seq: int = 0
    time_limit_sec: int = 0
    time_remaining_sec: int
    compliance: float
    suspicion: float
    patience: float
    leverage_exposed: float
    active_tactic: TacticID
    caller_lies_detected: int
    soft_tells: int = 0
    memory_flags: list[str]
    memory_entries: list[dict[str, str | None]] = Field(default_factory=list)
    intel_released: bool
    call_status: CallStatus
    last_intent: str | None = None
    last_move: str | None = None
    last_tone: str | None = None
    conflict_kind: str = ConflictKind.NONE.value
    reason_tags: list[str] = Field(default_factory=list)
    caller_archetype: str = CallerArchetype.UNKNOWN.value
    last_delta: StateDelta | None = None
    contradiction_detail: str | None = None
    evaluation_failed: bool = False
    loss_fallout: str | None = None
    relationship_stage: str = RelationshipStage.STRANGER.value
    known_name: str | None = None
    relationship_delta: float | None = None
    relationship_stage_after: str | None = None
    name_remembered_this_call: bool = False
    # Deal desk public allowlist (NEVER expose floor, rival_ceiling, or escrow_pin):
    caller_budget_cap_usd: int = 0
    broker_current_ask_usd: int = 0
    rival_bid_band: str = ""
    quoted_offer_usd: int = 0
    committed_offer_usd: int = 0
    escrow_staged_usd: int = 0
    required_earnest_pct: float = 0.35
    required_earnest_usd: int = 0
    leverage_discount_pct: float = 0.0
    settlement_status: SettlementStatus = "UNFUNDED"
    escrow_ref_short: str | None = None
    effective_floor_met: bool = False
    budget_exceeded_flag: bool = False
    deal_efficiency_pct: float | None = None
    deal_grade: Literal["S", "A", "B", "C"] | None = None


class StateVector(BaseModel):
    """Per-call deterministic psychological state."""

    model_config = ConfigDict(validate_assignment=True)

    call_sid: str
    caller_id: str
    chapter_id: str = "the_broker"
    difficulty: Difficulty
    turn_count: int = Field(default=0, ge=0)
    eval_seq: int = Field(default=0, ge=0)
    time_limit_sec: int = Field(gt=0)
    time_remaining_sec: int = Field(ge=0)
    compliance: float = Field(ge=0.0, le=1.0)
    suspicion: float = Field(ge=0.0, le=1.0)
    patience: float = Field(ge=0.0, le=1.0)
    leverage_exposed: float = Field(default=0.0, ge=0.0, le=1.0)
    active_tactic: TacticID
    tactic_history: list[TacticID] = Field(default_factory=list)
    memory_entries: list[MemoryEntry] = Field(default_factory=list)
    memory_flags: list[str] = Field(default_factory=list)
    caller_profile: CallerProfile = Field(default_factory=CallerProfile)
    caller_lies_detected: int = Field(default=0, ge=0)
    last_contradiction_detail: str | None = None
    last_conflict_kind: ConflictKind = ConflictKind.NONE
    last_conflict_detail: str | None = None
    last_move: str | None = None
    last_tone: str | None = None
    last_delta: StateDelta | None = None
    last_reason_tags: list[str] = Field(default_factory=list)
    last_private_read: str = ""
    last_probe_target: str = ""
    last_audio_clarity_low: bool = False
    last_evaluation_failed: bool = False
    session_intel_sentence: str
    session_story_id: str | None = None
    session_lead_id: str | None = None
    relationship_stage: RelationshipStage = RelationshipStage.STRANGER
    relationship_score_start: float = Field(default=0.20, ge=0.0, le=1.0)
    known_name: str | None = None
    session_given_name: str | None = None
    asked_name_this_call: bool = False
    should_ask_name: bool = False
    last_name_used_turn: int | None = None
    name_mismatch_detected: bool = False
    name_mismatch_value: str | None = None
    last_intel_repeat_requests: int = Field(default=0, ge=0)
    callback_recency: Literal["none", "immediate", "recent", "same_day", "later"] = "none"
    callback_probe_kind: str = "none"
    follow_up_addressed: bool = False
    interrupted_burst_occurred: bool = False
    intel_released: bool = False
    call_status: CallStatus = CallStatus.ACTIVE
    # Deal economics & settlement state (walkaway_floor, rival_ceiling, escrow_pin are SERVER-ONLY):
    market_clearing_price_usd: int = Field(default=0, ge=0)
    broker_walkaway_floor_usd: int = Field(default=0, ge=0)
    rival_ceiling_usd: int = Field(default=0, ge=0)
    escrow_pin: str | None = None
    caller_budget_cap_usd: int = Field(default=0, ge=0)
    broker_current_ask_usd: int = Field(default=0, ge=0)
    rival_bid_current_usd: int = Field(default=0, ge=0)
    quoted_offer_usd: int = Field(default=0, ge=0)
    committed_offer_usd: int = Field(default=0, ge=0)
    escrow_staged_usd: int = Field(default=0, ge=0)
    required_earnest_pct: float = Field(default=0.35, ge=0.0, le=1.0)
    required_earnest_usd: int = Field(default=0, ge=0)
    leverage_discount_pct: float = Field(default=0.0, ge=0.0, le=0.15)
    payment_rail: str = "escrow"
    settlement_status: SettlementStatus = "UNFUNDED"
    escrow_ref_short: str | None = None
    budget_exceeded_flag: bool = False
    bluff_paid_count: int = Field(default=0, ge=0)
    consecutive_eval_failures: int = Field(default=0, ge=0)
    deal_efficiency_pct: float | None = None
    deal_grade: Literal["S", "A", "B", "C"] | None = None

    @field_validator("memory_flags")
    @classmethod
    def _dedupe_memory_flags(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for flag in value:
            cleaned = str(flag).strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
        return result

    @property
    def is_terminal(self) -> bool:
        return self.call_status is not CallStatus.ACTIVE

    def to_ui_event(
        self,
        event: Literal["STATE_UPDATE", "SESSION_ENDED"] = "STATE_UPDATE",
        *,
        loss_fallout: str | None = None,
        relationship_delta: float | None = None,
        relationship_stage_after: str | None = None,
        name_remembered_this_call: bool = False,
    ) -> UIEvent:
        rounded_delta = (
            StateDelta(
                compliance=round(self.last_delta.compliance, 4),
                suspicion=round(self.last_delta.suspicion, 4),
                patience=round(self.last_delta.patience, 4),
                leverage_exposed=round(self.last_delta.leverage_exposed, 4),
            )
            if self.last_delta is not None
            else None
        )
        public_entries = [
            {
                "kind": entry.kind.value,
                "key": entry.key,
                "value": entry.value,
                "supersedes": entry.supersedes,
            }
            for entry in self.memory_entries
            if entry.kind is not MemoryKind.ASR_UNCLEAR
        ]
        visible_move = None if self.last_evaluation_failed else self.last_move
        is_ended = event == "SESSION_ENDED"
        from app.domain.services.economics import (
            compute_effective_floor,
            rival_bid_band,
        )

        eff_floor = (
            compute_effective_floor(self.broker_walkaway_floor_usd, self.leverage_discount_pct)
            if self.broker_walkaway_floor_usd > 0
            else 0
        )
        floor_met = eff_floor > 0 and self.committed_offer_usd >= eff_floor
        is_won_ended = is_ended and self.call_status is CallStatus.WON
        return UIEvent(
            event=event,
            chapter_id=self.chapter_id,
            call_sid=self.call_sid,
            turn_count=self.turn_count,
            eval_seq=self.eval_seq,
            time_limit_sec=self.time_limit_sec,
            time_remaining_sec=self.time_remaining_sec,
            compliance=round(self.compliance, 4),
            suspicion=round(self.suspicion, 4),
            patience=round(self.patience, 4),
            leverage_exposed=round(self.leverage_exposed, 4),
            active_tactic=self.active_tactic,
            caller_lies_detected=self.caller_lies_detected,
            soft_tells=self.caller_profile.soft_tells,
            memory_flags=list(self.memory_flags),
            memory_entries=public_entries,
            intel_released=self.intel_released,
            call_status=self.call_status,
            last_intent=visible_move,
            last_move=visible_move,
            last_tone=None if self.last_evaluation_failed else self.last_tone,
            conflict_kind=self.last_conflict_kind.value,
            reason_tags=list(self.last_reason_tags),
            caller_archetype=self.caller_profile.archetype.value,
            last_delta=rounded_delta,
            contradiction_detail=self.last_contradiction_detail,
            evaluation_failed=self.last_evaluation_failed,
            loss_fallout=loss_fallout if is_ended else None,
            relationship_stage=self.relationship_stage.value,
            known_name=self.known_name or self.session_given_name,
            relationship_delta=(
                round(relationship_delta, 4)
                if is_ended and relationship_delta is not None
                else None
            ),
            relationship_stage_after=relationship_stage_after if is_ended else None,
            name_remembered_this_call=name_remembered_this_call if is_ended else False,
            caller_budget_cap_usd=self.caller_budget_cap_usd,
            broker_current_ask_usd=self.broker_current_ask_usd,
            rival_bid_band=rival_bid_band(self.rival_bid_current_usd),
            quoted_offer_usd=self.quoted_offer_usd,
            committed_offer_usd=self.committed_offer_usd,
            escrow_staged_usd=self.escrow_staged_usd,
            required_earnest_pct=round(self.required_earnest_pct, 4),
            required_earnest_usd=self.required_earnest_usd,
            leverage_discount_pct=round(self.leverage_discount_pct, 4),
            settlement_status=self.settlement_status,
            escrow_ref_short=self.escrow_ref_short,
            effective_floor_met=floor_met,
            budget_exceeded_flag=self.budget_exceeded_flag,
            deal_efficiency_pct=self.deal_efficiency_pct if is_won_ended else None,
            deal_grade=self.deal_grade if is_won_ended else None,
        )
